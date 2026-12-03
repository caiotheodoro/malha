# DECISIONS — append-only

Format: **Dxxx — date — decision / rationale / evidence / alternatives rejected /
reversal clause.**

---

**D001 — 2026-11-23 — Name: `malha`.**
The Receita's cross-validation net turned into a training ground. Names the
adversary, is one word, is Brazilian, fits the single-word-instrument
convention. Alternatives rejected: `partida` (mechanism, weaker frame),
`balancete` (artifact, narrower), `apuracao` (outcome, ambiguous).
Reversal: rename before first public push only; after that, never.

**D002 — 2026-11-23 — Lead task mode: `auditoria`.**
Cleanest oracle, well-defined trivial floors, direct descendant of the
assay/proctor pattern; fastest path to a priced number. `escrituracao` and
`retificacao` ship later on the same worlds. Alternatives rejected:
escrituracao-first (novel vs FinBalance but months of doc→entry semantics
before a result); all-three-parallel (violates vertical-slice discipline).
Reversal: none needed — ordering only.

**D003 — 2026-11-23 — v1 scope: ECD + EFD-Contribuições, lucro_real only.**
Both federal RFB, same penalty law (Lei 8.218 art. 12), PIS/COFINS credit
chains are the highest-value real audit target, and cross-filing consistency
is already the malha mechanism. Rejected: ECD-only (loses the cross-obligation
novelty); +EFD-ICMS (state rules triple spec surface); +e-Social (later).
Reversal: additive only — scope can grow, never shrink silently.

**D004 — 2026-11-23 — Trained candidate on Tinker / Inkling-2-Mini; arms = deepseek + gemini + local qwen3-8b.**
User decision. Inkling-2-Mini (26B MoE, Apache-2.0, agent/tool-use oriented)
trains via Thinking Machines' Tinker LoRA/RL API — replaces the AWS lane from
the plumb precedent; VMs orchestrate, never train. Rejected: frontier-API-only
(weaker trained-story), open-weights-only (weak comparison row), Anthropic
(no arm). Fallback: `Qwen3-8B` if the Tinker gate fails — trigger documented
in HANDOFF Q1. Reversal: a DECISIONS entry + evidence if Inkling proves
unusable for RL.

**D005 — 2026-11-24 — Repo private until first priced results.**
Matches the published-repo pattern: open at the floors table, not before.
Reversal: none.

**D006 — 2026-11-24 — Spec tables seeded from `sped-br/python-sped` encodings, not camelot re-extraction.**
The vendored `registros.py` files encode the official leiaute field orders
and are machine-readable now; re-extracting from the Guia Prático PDFs is
duplicate work deferred to the verification task in `data/spec/EXTRACTION.md`.
Rejected: hand-transcription (unverifiable), akretion extractor (correct
approach but heavier; may still run as the cross-check). Reversal: if the
cross-check shows drift >0 on any v1 record, the affected record is corrected
and GEN_VERSION bumps — the test pool rotates.

**D007 — 2026-11-24 — Findings match defects by citation, not by class alone.**
A `flag_finding` only counts as recovering a defect when its citation hits the
defect's anchor (same record, and same key when the anchor names one — num_doc,
cod_part, num_lcto). Consequence, measured on `results/first_numbers.json`:
`flag_everything` scores recall 0.0 even while naming every class, because a
blanket citation carries no anchor. This is deliberate — "there is an error
somewhere" is not an audit finding; the agent must point at the record.
Reversal: if an anchor type proves unresolvable from the agent-visible
surface, that class's anchor is redesigned and the change is logged here.

**D008 — 2026-11-24 — Post-tag amendments logged before first code commit.**
Three edits landed after `prereg-v1`, all corrections rather than scope change:
(a) `CONTRACTS.md` CNPJ wording — "verifiably unassigned" overclaims; replaced
by the declared `99.xxx.xxx` convention plus a stated residual-uncertainty
note. (b) `taxonomy.json` — `coa_referencial_gap` cited C051 (not in v1
coverage); corrected to I051. (c) `efd_contrib_v1.json` regenerated with
documented OVERRIDES: vendored `python-sped` omits `CNPJ`/`TIPO_ESCRIT`/
`IND_SIT_ESP` from EFD 0000, `CNPJ` from 0150, `CNPJ` from C010 vs the Guia
Prático leiaute — corrections live in `scripts/extract_spec.py` where a
reviewer can check them field-by-field. Reversal: if the official-spec
cross-check (`data/spec/EXTRACTION.md`) shows any override is wrong, the
record is corrected and GEN_VERSION bumps.

**D009 — 2026-11-24 — Tinker smoke gate result: key valid, billing blocked.**
`TINKER_API_KEY` authenticates against tinker 0.39.2 (org
`org-email-redacted`); `get_server_capabilities` returns 402 — the org
has no payment method/quota. C3 training arm stays blocked until billing is
resolved by the user. Gemini arm verified the same session (50 models incl.
gemini-2.5-pro/flash via the OpenAI-compatible v1beta surface). Deprecation
noted: use `tinker.RestClient`, not `ServiceClient.get_server_capabilities`,
in the real driver. Reversal: none — unblocking is an account action, not a
repo change.

**D010 — 2026-11-24 — Pilot caveat: current defect surface is rule-detectable only.**
The 5-seed pilot (`results/rollout_pilot.json`, 8 injected defects) shows
gemini-flash tying malha_rules at 0.00 loss. This validates plumbing — tools,
env guardrails, scoring, intervals — but NOT C2: every implemented injector is
recoverable by `run_check`, so an agent that calls it once inherits the
engine's answers. The load-bearing test requires substantive classes
(`pis_cofins_ineligible_credit`, `cutoff_violation`, `transitoria_parking`,
`expense_personal_mixed`) before any capability claim. No headline is drawn
from this table.

## D011 — substantive injectors landed; rules arm is no longer the ceiling

Four judgment classes implemented: `transitoria_parking`, `expense_personal_mixed`,
`cutoff_violation`, `pis_cofins_ineligible_credit`. Post-injection the world is
re-derived (balancetes/J100/J150/apuração recomputed) so artifacts stay
self-consistent except the injected break — an honest requirement discovered
when the first draft left M-block totals stale.

Oracle gate for these classes verifies the injected *fact* by recomputing
artifacts (posting lines, C170 CST/BC fields, doc-vs-posting month), not by
matching engine findings — the engine must stay silent on them, which is C2's
premise. Loss pricing: each carries `vl_doc` for the P(autuação)×(1+0.75)
profile formula.

First single-world probe (seed 77, two substantive defects): malha_rules and
file_as_is tie at 20,806.46 (both blind); gemini-flash found both defects,
0.00. A signal, not a result — the 5-seed mixed batch follows.

## D012 — within-episode variance is a measurement problem, priced in

5-seed substantive batch (1 judgment + 1 engine class per world, TOOL_BUDGET=60):
gemini-flash scored 2/2 on three worlds and 0/2 on two. Diagnostics at
budget 150 showed the mechanism is not the cap but path variance: seed103
re-ran clean (both defects, call 31); seed102 submitted *clean* at call 41 —
a true miss that even skipped an engine-detectable defect.

Consequence: single episodes are not estimates. API-arm episodes run k≥3
per world; the reported loss is the per-world mean and the run spread is
published beside it (assay's same lesson: a deterministic arm never whiffs,
an agent's variance is part of what you're measuring). TOOL_BUDGET=60 stays
the registered instrument; MALHA_TOOL_BUDGET overrides it for diagnostics
only — headline numbers always carry the budget.

## D013 — first C2 verdict: agent capability yes, reliability no (k=3)

5 worlds × 3 episodes at TOOL_BUDGET=60, mixed defect draws (1 substantive +
1 engine-detectable each). Per-world means: gemini-flash hits 0.00 on two
worlds and whiffs often enough elsewhere that the mean priced loss runs
+4,134.03 vs malha_rules, 95% CI [-2,346, +12,220] — NOT separated, trending
against the agent. vs file_as_is -18,324.88 [-29,800, -6,850] separated.

Within-world spreads are the mechanism: seed103 produced 74,305.80 / 0.00 /
41,113.36 on three identical episodes. The engine deterministically pockets
its class every world (tp=1, fn=1 on all five). Capability exists (0.00 is
achievable); reliability doesn't (whiff probability ~1/3-1/2 at temp 0.0).

C2 as registered — "an agentic LLM beats malha_rules on substantive classes,
priced" — is currently contradicted, which is a publishable branch: the
engine is the load-bearing component. Open follow-ups: does a stronger arm
(gemini-pro) shrink the whiff rate; does k→5 tighten the interval; does the
agent's hit rate scale with the number of injected defects.

## D014 — C3 training path amended: qwen3-8b on Kaggle + Modal free tiers

Tinker's free tier is checkpoint STORAGE only (100GB / 100 checkpoints —
storage was never the constraint; compute was). Training is pay-as-you-go
credits, billing still 402-blocked, and the owner declined to add a credit
balance. C3's vehicle changes: Inkling-2-Mini × Tinker → **qwen3-8b ×
Kaggle free GPU (30h/wk P100/T4) + Modal free credits ($30/mo)**.
Modal covers SFT + smoke iterations; Kaggle's weekly quota covers GRPO.

The claim is untouched: "a trained open model closes on/beats frontier API
arms and malha_rules at mean−1SD across seeds." qwen3-8b was already the
pre-registered local arm — the subject swap preserves arm comparability.
Inkling-2-Mini stays in the arm table as zero-shot only (HF weights are
Apache-2.0; local CPU inference is a documented maybe, not a gate).

## D014 — C3 SFT smoke: PASS on free-tier Kaggle (2026-11-24)

Kaggle kernel `caiotheodor/malha-sft-v1` v11, Tesla T4 (no bf16, plain
bf16-emulated compute), unsloth Qwen3-8B-bnb-4bit + LoRA r=16.

- 14 traces x 2 epochs, 4 optimizer steps, **340s train**, train_loss
  0.5429, mean_token_accuracy 0.9068. Full wall clock ~14 min incl.
  unsloth install + 5GB model download.
- Output: `models/lora-qwen3-8b-v1/` (449MB, gitignored; kernel output
  remains fetchable via `kaggle kernels output`).
- Quota observed: ~0.25 GPU-h of the 30h/week T4 pool — the smoke is
  cheap; a 100-trace run would still be <2h. GRPO (rollout-heavy) is
  the budget question, not SFT.
- T4 gotchas hit, all fixed in-tree: trl renamed `max_seq_length`,
  `warmup_ratio`, `tokenizer`; transformers auto-enables bf16 (T4 has
  none); fp16 + GradScaler can't unscale bf16 grads. Final config:
  `bf16: False`, no fp16, adaptive signature filtering.
- Reversal clause: if GRPO rollout compute blows the weekly pool, C3
  falls back to SFT-only claims per the pre-reg amendment (D011).

## D015 — C2: capability verdict is model-dependent (2026-11-24)

gemini-4-hydrogen k=3 on the same 5 substantive worlds (same defects,
same budget): 14/15 episodes at 0.00 loss, precision 1.0, mean 983 BRL.

Margins (paired bootstrap, worlds resampled):
- vs file_as_is -32.2k CI [-54.3k, -12.7k] SEPARATED
- vs flag_everything -35.9k CI [-58.0k, -16.4k] SEPARATED (beats floor)
- vs malha_rules -9.9k CI [-26.0k, +262] not separated (upper +262)

D012's "capability yes, reliability no" refines: bimodal whiffs are a
flash/pro property — flash [74.3k,0,41.1k] on seed103 where hydrogen
went [0,0,0]; pro over-flags (precision 0.30-0.52) where hydrogen never
raises a false finding. The C2 claim vs malha_rules is one world short
of separation at n=5 — the ~30-world scale-up is the deciding run.

## D016 — C2 verdict at n=30: hydrogen matches-or-loses to rules on mean loss (2026-11-24)

30 worlds x k=3 episodes, mixed draws (1 judgment + 1 engine-detectable,
all 15 classes in rotation), gemini-4-hydrogen, TOOL_BUDGET=60.
Paired bootstrap over worlds:

- vs file_as_is -12.0k CI [-17.9k, -6.8k] SEPARATED
- vs flag_everything -15.8k CI [-21.7k, -10.5k] SEPARATED (beats floor)
- vs malha_rules +3.2k CI [-1.5k, +8.3k] NOT separated, mean positive

Hydrogen: 14/30 worlds fully clean, 10/30 deterministic misses (identical
[X,X,X] across episodes — whole classes systematically invisible), mean
12.3k. D015's n=5 lean (-9.9k vs rules) REVERSED at n=30 — small-n
artifact, exactly what the scale-up was for. Pre-registered reading:
capability confirmed (floor + file_as_is margins), superiority over the
deterministic engine NOT established — the honest-negative branch stands
until a stronger-arm or trained-arm run. Failure-mode taxonomy: flash =
stochastic per-episode whiffs; pro = over-flagging (precision 0.3-0.5);
hydrogen = deterministic per-class blindness.

## D017 — SFT v2: 80-trace run green on Kaggle T4 (2026-11-25)

Dataset v2 = 80 traces (5 rules-gold + 75 perfect hydrogen/flash episodes
from the 30-world C2 pool). train_loss 0.390 (vs 0.543 on 14 traces),
n_traces 80, kernel malha-sft-v2. Adapter at models/lora-qwen3-8b-v2/
(gitignored). trajectory_to_messages tool-pairing made queue-based —
hydrogen's uneven tool-result sequences broke the index arithmetic.

## D018 — SFT-v2 behavioral negative: format-competent, task-incompetent (2026-11-25)

qwen3-8b + SFT-v2 adapter evaluated on locked seeds 201-205 (k=1, protocol-
matched, Kaggle kernel malha-qwen-eval): ZERO flag_finding calls on all 5
seeds. Probe raw generations show perfect parseable tool-call format — the
model opens episodes correctly (run_check, list_records) then loops the
same list_records call until budget exhaustion, or submits early empty.
Mean loss ~18k ≈ file_as_is. Base qwen3-8b by contrast is erratic (zero-
flag on 3 seeds, 53-finding spam on seed202) — mean ~11.4k. SFT on 80
imitation traces taught surface openings without task competence: exactly
the iron-law-4 bad case. This raises the stakes on the GRPO stage rather
than closing it — continuous expected-loss reward gives advantage signal
wherever behavior varies, even without binary solves. Base rows committed
at results/qwen_eval_base_rows.json. Reversal clause: if GRPO reward does
not move within the first smoke iterations, the honest report is that 8B
imitation on long-horizon audit traces is a dead end at this scale.

## D019 — GRPO smoke: pipeline green, zero advantage variance from SFT init (2026-11-25)

malha-grpo-smoke v5 completed seeds 301-302, k=4. Mechanics verified:
rollouts, scoring, update loop all execute on T4. Cost measured at
~4,100-4,300s/iteration (vs 30-40min estimated) — weekly pool yields
~26 iterations, not 45; budget amendment. The decisive measurement:
reward_std = 0.0 on both seeds — all 4 episodes produce byte-identical
losses (degenerate loop is attractor-deep even at temperature 1.0), so
episodes_trained = 0. Iron law 4 confirmed inverted: the SFT checkpoint
is a WORSE RL init than base, because base qwen is erratic (variance
exists: zero-flag vs 53-finding spam) while SFT collapsed it. Amendment:
GRPO v2 initializes from BASE qwen3-8b, not the SFT adapter. Reversal
clause: if base-init also shows reward_std ~0 across the first smoke
seeds, 8B-scale RL on long-horizon audit is a dead end at this budget
and the honest negative is the report.

## D020 — 8B-scale RL dead-end confirmed: the negative is the report (2026-11-25)

Seeds 303-304 (cutoff_violation, duplicate_posting — the latter pattern-
visible) with BASE qwen3-8b init at temperature 1.2: reward_std = 0.0,
episodes_trained = 0, identical losses across all k=4 episodes on both
worlds. Combined with v6 (seeds 301-302, same result) the reversal clause
of D019 is met: across 4 seeds spanning the taxonomy's hardness range,
qwen3-8b produces zero outcome variance regardless of init (base or SFT)
or temperature. Mechanism: the degenerate investigation loop is an
attractor deep enough that sampling does not escape it — behavioral
variance collapses before outcome variance can exist. RL cannot start
because there is nothing to reinforce. C3 as pre-registered (free-tier
SFT→GRPO on 8B) is a measured dead end, not an unattempted one: SFT
smoke, adapter training, eval, and two GRPO init variants all ran; the
pipeline is green end-to-end and the failure is in the model class, not
the machinery. What remains live for C3-scale claims is outside the
free-tier constraint (larger model class or paid compute) and is not
pursued in this repo's current pass. Iteration cost measurement stands:
~2,700-4,300s per k=4 iteration on T4, dominated by degenerate full-
budget rollouts.

## D021 — deepseek n=30: first separated verdict — agents can be decisively worse than rules (2026-11-25)

deepseek-v4-pro (opencode-go), 30 worlds x k=3, same pool/protocol as D016.
Paired bootstrap: vs file_as_is -10.4k CI [-15.2k, -5.9k] separated; vs
flag_everything -14.2k CI [-18.9k, -9.7k] separated (beats floor); vs
malha_rules +4.8k CI [+1.3k, +8.8k] — SEPARATED POSITIVE. The first arm
whose interval against the deterministic engine excludes zero: deepseek
is decisively WORSE than malha_rules on expected loss. Failure shape:
stochastic bimodal episodes like flash (same world produces [0, 0, 55.8k]),
but precision never collapses (0.67-1.0 across worlds) — when it engages
it is careful; the losses come from episodes that never engage at all.
C2 reading across both n=30 tables: no agent arm beats the deterministic
engine; hydrogen trends worse without separating, deepseek separates in
the negative. The pre-registered honest-negative branch is now supported
by a statistically separated result, not merely absence of separation.

## D022 — public artifacts: HF collection published (2026-11-25)

Collection: https://huggingface.co/collections/caiotheodoro/malha-6b071d26ff68721ad0fcabb4
- datasets/caiotheodoro/malha-benchmark — 30 worlds + taxonomy + both n=30 tables
- datasets/caiotheodoro/malha-traces — 80 verified SFT traces, card carries the measured negative
- caiotheodoro/malha-qwen3-8b-sft-v2 — adapter, card leads with the zero-findings result
Negative results are in the cards, not the footnotes — the publish unit is the measurement, not the artifact alone.

## D023 — class-conditional slice: capability is real, selectivity is the failure (2026-11-25)

results/class_slice.json — findings re-scored per episode from trajectories,
defect instances attributed by class (substantive vs engine-detectable),
90 episodes per arm. Hydrogen recall 0.578 on BOTH slices; deepseek 0.289
substantive vs 0.533 engine. malha_rules recall ~0.5 across mixed worlds
by construction (catches engine class, blind on substantive). The
publishable inversion: on the substantive slice hydrogen recall 0.578 vs
rules 0.0 — agents add real capability exactly where the engine is
blind — yet the engine wins overall because agent misses are NON-SELECTIVE:
hydrogen loses more money to uncaught engine-detectable defects (7.1k/ep)
than to substantive ones (4.7k/ep), defects the rules engine catches for
free. The agent failure is not absence of judgment; it is absence of the
boring reliability the engine has for free. Hydrogen fp cost exactly 0.00
across 90 episodes — never once over-flags; pro's over-flagging is a
model property, not an agent property.

## D024 — loss-profile sensitivity: the verdict is a regime map, not a boolean (2026-11-25)

results/loss_profile_sensitivity.json — every episode re-scored under
conservative/neutral/aggressive P(autuacao) = 0.05/0.15/0.40, paired
bootstrap vs malha_rules recomputed. (Caveat: small divergence from the
headline n=30 numbers — sensitivity uses trajectory re-scoring; treat as
regime shape, not point estimates.) Shape: conservative enforcement —
BOTH agents decisively worse (hydrogen +5.1k CI [+1.1k, +9.7k], deepseek
+5.4k CI [+2.4k, +8.9k], both separated). Neutral — deepseek separated
worse, hydrogen interval crosses zero. Aggressive — hydrogen flips sign
(-3.3k, crosses zero): its substantive recall (0.578 vs 0) increasingly
compensates the non-selective misses as the engine's blindness gets
expensive. Mechanism: rules blindness is priced by enforcement intensity.
The honest C2 framing is a regime map over a declared judgment parameter,
not a single verdict — this directly answers the comparator-design critique.

## D025 — v2 generator corrections and pre-registration freeze (2026-11-25)

Three v1 defects in the generator/injectors corrected under GEN_VERSION 2.0
(v1 frozen artifacts untouched; v1 numbers already published stand):

1. `sequence_gap` injector renumbered the last lançamento +2, vacating TWO
   sequence numbers per injected defect — one injected defect surfaced two
   MALHA-SEQ-GAP findings, so an honest double-confirmation priced as a
   false positive. v2 renumbers +1: exactly one gap per injection.
2. `nfe_value_mismatch` scaled only the recognition posting. Economy texture
   posts aux lançamentos (payment/CMV) sharing the doc_id; an unscaled aux
   line at exact VL_DOC satisfied MALHA-DOC-VAL's any-citing-line test and
   made the defect invisible on some seeds (seed 13 reproduced). v2 scales
   every doc-linked posting: the books are consistently wrong against the
   filed document, which is the defect's intent.
3. Taxonomy extended to 19 classes (4 scan-substantive), `taxonomy.json`
   version 2.0. v1's 15 entries unchanged.

PRE-REGISTRATION-V2.md frozen at tag `prereg-v2` before any paid API or GPU
evaluation on v2 worlds. Test pool seeds 501–530 locked there; smoke seeds
101–105 produce no evidence.

## D026 — v2 surface compression: the horizon gate was architecturally unreachable (2026-11-25)

Smoke/curation measurement before any confirmatory analysis: fixed episode
overhead (system prompt + brief) was ~3,050 tokens — the system prompt 555,
the user brief ~2,494 (schema dump ~1,500, file listing ~800, duplicated
tool docs ~850). Pre-reg §8 gates 8B evaluation on 95th-pct trajectories
≤3,500 tokens; with 3,050 fixed, even a zero-call episode nearly breached
the gate. Early curation rejections confirmed: seed301 ~9,807 tokens.

This is an implementation bug against V2_PLAN's horizon-compression design,
not a spec change: the compressed surface keeps every element the design
requires (baseline lock-in, scan map, taxonomy, key-column schema) and drops
what duplicated the API tool declarations or is one cheap SELECT away.
Fixed overhead now ~897 tokens. Compressed: env instruction (tool docs
dropped — the tool schemas already declare them), key-columns-only schema
table, file listing dropped (SQL covers records; scan list already in the
instruction), system prompt tightened. Observation format unchanged.

Cost: 12 completed pilot-matrix episodes (verbose surface) scrapped before
any analysis — they are not comparable to compressed-surface episodes and
never entered a table. Matrix restarted on the compressed surface. The
change predates all confirmatory measurement; pre-reg text itself is
untouched (it never specified surface verbosity — correctly, as that is
implementation).

## D026 addendum — curation-time budget compression (2026-11-25)

SFT trace curation runs with MALHA_TOOL_BUDGET_V2=15 (eval remains 25):
frontier agents use the full 25-call budget by default, so unshaped episodes
structurally exceed the 3,500-token horizon even on the compressed surface.
Curation-time budget compression selects efficient behavior at the source;
it is trace collection, not measurement — no eval number is affected.

## D027 — citation schema was unlearnable; rejection messages now teach it (2026-11-25)

Pre-matrix smoke on seed502: the agent correctly detected scan_cutoff_delivery
and failed to flag it FIVE times — every attempt UNBACKED_CITATION because it
put the scan id in `record` and a column name in `key`. Scan-defect flag rate
was effectively 0% despite correct detection: the matrix would have measured
schema friction, not capability. Fix: rejection messages now carry the exact
well-formed citation format (record = SPED record type or OCR; key = the
VALUE), the system prompt has three concrete examples, and agents are told
never to repeat a malformed citation. Post-fix smoke: scan_cutoff_delivery
flagged, zero rejections. 9 pre-fix matrix episodes purged pre-analysis;
matrix restarted. This predates all confirmatory measurement.

## D028 — scorer FP semantics, adjacency backing, expert synthesis (2026-11-25)

Three coupled corrections, all pre-analysis (no confirmatory result exists yet),
all offline-rescoreable because episodes store raw findings+defects:

1. **Scorer FP semantics.** The v1-inherited scorer counted correct-but-redundant
   findings as false positives: the deterministic pre-pass emits one finding per
   anchor key, so a multi-anchor defect (e.g. coa_referencial_gap with two ghost
   accounts) scored 1 TP + 1 FP. A false positive is a false accusation, not a
   repeated true one: findings matching ANY defect in class+anchor now count as
   `redundant` telemetry, never FP. Loss pricing uses the corrected FP count.
   v1/v2 comparability is preserved by uniform offline rescoring.
2. **Adjacency backing in the verifier.** sequence_gap's anchor is a MISSING
   num_lcto — a record that exists nowhere, so no receipt could ever observe it
   and the class was unflaggable under strict backing. Numeric-key citations are
   now backed when the receipt observed the key's immediate numeric neighbours
   in the same record type: absence evidence is inherently adjacency evidence.
3. **Expert trace synthesis.** Live API-agent trace curation admitted ~0 traces
   at the 3500-token gate (compressed-surface episodes run 5-7k tokens — this is
   itself a horizon-compression finding for the paper). Stage-1 SFT traces are
   instead synthesized by a scripted expert playing the REAL v2 environment —
   genuine receipts, real hash chain, fail-closed verification enforced — with
   oracle knowledge of the defect mixture, admitted under the same zero-FP +
   length gate, tightened to zero-FN on defective worlds. GRPO shapes judgment
   on top; Stage 1 only teaches format, citation discipline and commitment.
   Reversal clause: if curated agent traces at the gate become available in
   sufficient number, retrain Stage 1 on them and compare.

Also discovered: schema_text in the episode brief shows renamed key columns
(descr vs descr_compl, dc vs ind_dc) that do not match the real sqlite schema —
agents recover via SQL error feedback at some budget cost. Documented as known
friction; not worth a third matrix restart. Fixed for the expert.

## D029 — API cost capture: exact where possible, estimated for early episodes (2026-11-25)

Pre-reg §6 requires exact API cost per arm. Token-usage capture was added to
the v2 driver after the clean-noise matrix was already running (episodes did
carry home raw messages in results/v2/traj/*.messages.json). Cost reporting
rule: episodes launched after the capture landed carry exact prompt/completion
token counts in the episode row; earlier episodes are priced from the stored
message transcripts with the provider's published per-token prices and a
documented tokenizer estimate, flagged `cost_method: estimated` in the table.
The sensitivity analysis uses exact-cost episodes wherever they exist.

## D030 — deepseek arm is deepseek-v4.1-flash, not v4-pro (2026-11-25)

Cost control decision by the investigator before any confirmatory analysis:
v4-pro priced the deepseek matrix at ~$50-100 (reasoning tokens dominate and
are invisible in transcripts); v4.1-flash is $0.12/1M in, $0.48/1M out —
roughly 5-10x cheaper. The arm is renamed `+deepseek-flash` in all rows so it
can never be confused with v4-pro measurements. The 7 diagnostic v4-pro
episodes were purged. This changes what the deepseek cell measures (a cheaper,
weaker model) — it is a family substitution, disclosed in the paper's arm
specification, and the gemini-flash comparison is unaffected.

## D031 — SFT degeneracy: instant-submit; expert traces gain mandatory depth (2026-11-25)

First MLX SFT checkpoint (320 iters, loss 0.059) passed the literal behavioral
gate but is degenerate on locked seeds: episodes end in 2 tool calls (6-8s),
true positives attributable entirely to the deterministic baseline. Root cause
is the expert-trace distribution: mean 5 calls with many 2-4 call traces, and
clean-negative traces teaching survey→submit with no investigation. Fix:
expert synthesis now mandates investigation depth on every world — scan
inspection, a postings-vs-docs coverage cross-check, and a transitória probe
before negative commitment — so investigation-before-commitment is the learned
pattern. The v1 checkpoint and its eval rows are discarded; retraining on the
regenerated distribution. This is exactly the failure the Stage-1 screen
exists to catch; the gate probe is strengthened to require >=1 flag on EACH
probe world of a defective world, not aggregate.

## D032 — GRPO initialization reversed to base after reversal-clause firing (2026-11-26)

*(Consolidated from stray root `DECISIONS.md`, which had duplicated the `D031`
number.)* Stage-2 smoke (seeds 301–302, 2 samples, temp 0.9) initialized from
the SFT v2 checkpoint produced `reward_std = 0.0` on every group: the SFT
policy never flags at any sampled temperature (0/30 model-origin findings on
locked seeds). Salvage: initialize GRPO from base `Qwen3-8B` with fresh LoRA
(`--adapter none`). Base-init smoke (`training/grpo_report.json`) also produced
`reward_std = 0.0` on all 3 iterations under unshaped terminal reward —
confirming that terminal-only reward cannot bootstrap RL at 8B scale.

## D033 — v2.1 harness audit fixes, true VLM vision arm, and ledger-shaped GRPO (2026-11-26)

Post-v2.0 audit uncovered three implementation defects confounding the v2.0
matrix, plus one missing component from `V2_PLAN.md`:

1. **`adjudicate_warning` schema mismatch (228/243 calls errored).**
   `TOOLS_V2` in `src/malha/model/api.py` declared `(warning_id, verdict:
   "confirmed"|"benign")`, whereas `AuditoriaEnvV2._t_adjudicate` expected
   `(finding_id, verdict: "confirm"|"dismiss")`. Every v2.0 agent arm therefore
   scored 0/12 on `sequence_gap` while `malha_rules` scored 4/4. Fixed in both
   `env.py` and `api.py` with regression test.
2. **`schema_text` column-name mismatch.** `KEY_COLS` in `sql_index.py`
   advertised nonexistent columns (`dc`, `descr`, `vl_tot_ap`, `nnf`, `vnf`,
   `cnpj_dest`, `bbox`) across 6 tables. Fixed and regression-tested.
3. **Text-only "multimodal" arm.** `inspect_scan` returned only cached
   Tesseract text spans; no agent arm ever received scan PNG pixels. Added
   `AuditoriaEnvV2.scan_image_b64()` and `vision=True` in `ApiArmV2` under the
   distinct arm prefix `agent_v2_vlm+<model>` so VLM vision recovery under scan
   noise is tested honestly alongside text-only `agent_v2_ledger`.
4. **Prompt balance.** `SYSTEM_V2` previously listed a 4-bullet checklist only
   for `scan_*` classes, starving book-substantive classes (`cutoff_violation`,
   `pis_cofins_ineligible_credit`, `transitoria_parking`). Balanced to cover
   both book-side and scan-side substantive checks.
5. **Ledger-shaped warm-up GRPO (`V2_PLAN.md §5.3`).** `training/mlx_grpo.py`
   had omitted the programmatic retrieval-hit + ledger-verified-flag warm-up
   shaping designed to break `reward_std = 0.0`. Implemented deterministically
   (zero LLM judge) for an unconfounded H4 test.

**Governance:** Frozen v2.0 rows (`results/v2/episodes_api.jsonl`) are
preserved untouched as the pre-fix baseline. All post-fix runs write to
`results/v2/episodes_v21.jsonl` under distinct arm names (`agent_v2_fixed+*`,
`agent_v2_vlm+*`) and are reported as the D033 amended analysis alongside the
original pre-registered v2.0 rows. Reversal clause: if `agent_v2_vlm` still
fails to beat `ocr_rules` on `noisy_scan`, or if ledger-shaped GRPO still fails
to beat `qwen3-8b-base`, both negative results stand without further tuning.

## D034 — template-prefill postmortem and corrected 8B locked-seed verdict (2026-11-27)

All 8B eval rows before commit `eval: same template-prefill parsing fix` are
corrupted and frozen out of analysis: Qwen3's chat template pre-fills the
opening `<tool_call>` tag in the prompt, so the parser missed the first emitted
call of every turn and the harness executed a later call instead. The correct
post-fix measurement is `results/v2/qwen8b_postfix_analysis.json` (30/30 locked
seeds for both arms, seeds 501–530).

The decomposition matters: v2 episode scores are UNION scores — deterministic
baseline findings are locked before the agent acts and must not be mistaken for
model capability. Under the corrected harness:

- Union expected loss: base R$17,787 vs SFT R$19,645 mean. Paired bootstrap
  SFT−base = +R$1,857, CI95 [−R$142, +R$4,883]; not separated.
- Base emitted 22 model-origin/adjudicated findings across 30 episodes, but
  only 7 matched any injected defect and only 2 were marginal true positives
  beyond the deterministic baseline (both `sequence_gap` adjudications);
  18/30 episodes had zero model-origin findings.
- SFT emitted zero model-origin findings in 30/30 episodes and therefore zero
  marginal true positives beyond baseline.
- Neither arm recovered any book-judgment or scan-substantive instance. The
  high union recall on engine-detectable classes is baseline recall, not 8B
  reasoning.

Postmortem correction to the earlier imitation-ceiling language: the pre-fix
numbers did not prove the ceiling. The corrected numbers do prove the narrower
SFT result — imitation contributes no measured capability beyond the locked
deterministic baseline — while base Qwen shows sparse but mostly non-marginal
flag/adjudication behavior. The unresolved capability gap is substantive book
judgment plus scan perception, not basic tool syntax.

## D035 — GRPO shaping anneal floors at 0.2, not zero (2026-11-27)

`training/mlx_grpo.py` implements the ledger-shaped warm-up coefficient as
`max(0.2, 1.0 - 0.8 * iter/(iters-1))`, whereas the plan text described the
shaping term as annealed to zero. Rationale: a nonzero floor preserves dense
retrieval/flag-verification signal late enough to measure whether RL can start
at all; annealing exactly to zero would collapse back to the terminal-reward
case already shown to have zero variance. This is a training-design deviation,
not an eval-harness change: locked evals are unscaffolded and comparable.
Reversal clause: if the run validates, the final H4 eval comparison must be
made against base at the same locked seeds and any residual shaping effect is
excluded because shaping is training-time reward only.

## D036 — GRPO MLX implementation amendments: bounded context, span minibatch, adapter-only checkpoints (2026-11-27)

The first corrected MLX run reached backward only because shaped reward
variance was nonzero, then exposed two implementation defects: plain
`mx.value_and_grad` differentiated into frozen quantized weights
(`QuantizedMatmul::vjp`), and MLX's inference attention kernel has no backward
logsumexp at Qwen3 head-dim 128. The training path now differentiates only
`model.trainable_parameters()` and dispatches attention through the
backward-capable full kernel by padding q/k/v with two mathematically inert
zero channels during training.

Exact all-span MLX backward is not computationally feasible for v2 audit
trajectories on this machine: the first k=4 group needed 2,675s for rollouts
and produced 64 spans; measured backward cost rises from ~48s at 2,048 tokens
to ~189s at 4,096 tokens per span. The implementation therefore restores the
Kaggle kernel's already-specified `MAX_CTX=4096` / `MAX_NEW=512` bounds and
uses a uniform random minibatch of 8 spans per update. This is standard
stochastic policy-gradient optimization: the sampled mean is an unbiased
estimator of the mean full-trajectory span loss up to a positive constant
absorbed by the learning rate. Reward computation and locked evaluation are
unchanged. Reversal clause: a positive H4 result is valid as bounded-context,
minibatched RL training, not as proof of exact full-batch GRPO; a negative result is
evidence at this compute/optimization budget, not proof that exact large-batch
GRPO cannot work.

Finally, GRPO checkpoints now save only LoRA `trainable_parameters()`. The
earlier `model.save_weights` behavior serialized the frozen quantized base as a
4.7GB pseudo-adapter; that artifact is invalid as an adapter, superseded before
any successful update, and excluded from backup/analysis.

## D037 — flash-class/model substitution confounds in v2.1 API arms (2026-11-27)

D030 already substituted `deepseek-v4.1-flash` for `deepseek-v4-pro` for cost;
those rows measure the cheaper reasoning-flash model, not the frontier pro
model originally probed. v2.1 adds a second substitution: the true pixel-vision
arm uses `glm-5.3-flash` through OpenCode because it is the available
vision-capable tool-calling endpoint under the project quota, not because it is
the same model as either v2.0 flash arm. Consequently, comparisons between
`agent_v2_vlm+glm-flash` and `agent_v2_fixed+deepseek-flash` confound modality
with model family/provider. They are valid arm-level measurements, not causal
evidence that pixels alone caused the delta.

The disentangling control is `agent_v2_fixed+glm-flash` versus
`agent_v2_vlm+glm-flash` on identical worlds: same model, same harness, only
OCR-text versus pixel-image access. The frontier-reasoning arm remains an owed
separate experiment and is not smuggled into any claim. Reversal clause: if the
same-model control does not separate, paper language must say only that the
measured GLM vision arm beats the OCR/noisy baselines, not that vision in
general or frontier reasoning caused the result; no v2.1 claim is extrapolated
to deepseek-pro, gemini-pro, or frontier reasoning models without a new arm.

## D038 — GRPO reward scaling corrected after observing flag-spam hacking (2026-11-27)

The first bounded MLX run validated mechanically (`reward_std > 0`) but exposed
a reward-design implementation error before H4 could be interpreted. Its loss
term was normalized by `receita`, while the shaping terms were unnormalized
constants: up to +0.15 per verified flag capped only by defect count, plus a
submission bonus. With receita around R$200k, one verified-flag bonus was worth
roughly R$30k of statutory loss — far outside the `V2_PLAN.md` §5.3 relative
weighting of +R$500 against multi-thousand-BRL episode losses. The behavior
immediately predicted by that error appeared in the run itself: mean reward
rose 0.0025 → 0.1194 → 0.3734 over iterations 0–2 while false positives rose
0 → 3 → 13 and `n_model_flags` rose 0 → 3 → 13. Those iterations are therefore
evidence of reward hacking under a misspecified scaffold, not evidence of audit
capability or of H4.

The corrected implementation preserves the plan's relative BRL weighting while
keeping the report's receita-normalized units: the +R$500 retrieval/verified-flag
terms and −R$100 rejection penalty are divided by the same receita as the loss
term; the verified-flag term is binary (crossing the ledger-verification
threshold once), not per-flag; retrieval targets exclude defects already
covered by the deterministic baseline, matching the function's non-baseline
contract; and the undocumented submission bonus is removed.
The pre-correction report is frozen as
`training/grpo_report_reward_scaling_bug.json`; training restarts from the base
LoRA rather than continuing a checkpoint already optimized toward the hack.
Reversal clause: if the corrected run cannot sustain nonzero reward variance,
that negative result is attributable to the corrected reward/compute budget,
not to the invalidated first run; if it validates and trains, locked evaluation
remains unscaffolded pure statutory loss exactly as pre-registered.

## D039 — residual local-GRPO protocol simplifications (2026-11-27)

Even after D036/D038, the Apple-Silicon MLX run is a bounded local implementation
of the planned GRPO experiment, not a bit-exact execution of every training
scaffold in `V2_PLAN.md` §5.3. The remaining simplifications are: no frozen
reference-model KL term (the planned $\beta=0.01$ KL is omitted to avoid a second
8B forward model in unified memory), no dynamic-sampling solve-rate band (the
fixed train seeds 301–308 are cycled instead), training rollouts use 16 turns and
512 new tokens per turn while locked evaluation uses 25 turns and 700 new tokens,
and left-truncation at `MAX_CTX=4096` can remove early instructions on long
histories. These choices bias toward a conservative compute-feasibility test:
they can make training weaker or train/eval behaviour mismatched, but they do not
scaffold the locked evaluation itself. Reversal clause: any H4 result must be
reported with these exact simplifications; a negative result does not refute
full-KL, dynamically sampled, longer-horizon GRPO at larger compute.

## D040 — corrected-GRPO crash resume at iter14 (2026-11-28)

The first corrected run reached iter13 and then crashed at iter14 when the model
emitted the non-schema tool name `ocr_spans`; `Action` validation correctly
rejected it, but the rollout harness treated that validation error as fatal.
The harness now feeds invalid-tool errors back as tool output instead of
crashing. Training was resumed from the iter13 LoRA checkpoint with the original
seed schedule and shape anneal (`--start-iter 14`), but Adam optimizer state was
not checkpointed and therefore restarted fresh. This is a small additional
training deviation confined to the final two iterations; locked evaluation
remains unaffected. Reversal clause: if the final H4 outcome is marginal, the
fresh-optimizer resume is a conservative training-quality caveat, not evidence
about the locked evaluation harness or about a fresh end-to-end GRPO run.

## D041 — agent_v1 same-model contrast completed; v1 usage telemetry absent (2026-11-29)

The owed `agent_v1+glm-flash` contrast completed all 90/90 clean locked episodes
(seeds 501–530, k=3) through the same OpenCode `glm-5.3-flash` endpoint used by
the v2.1 GLM arms. The run was executed on the Devin VM against an exact copy of
the committed clean locked pool because session-scoped secrets are not injectable
into the user's local shell; the world inputs, seeds, episode count, model,
endpoint, and scoring path were unchanged.

Result: the legacy fixed-query, pre-ledger v1 surface prices at mean
R$23,986.62/world versus R$5,699.12 for `agent_v2_vlm+glm-flash`; the paired
v1-minus-v2 delta is +R$18,287.50 [+12,020.21, +24,946.99], and
`malha_rules` beats v1 by R$8,267.70 [+2,135.40, +14,987.27]. This removes
model family as an explanation of the architectural reversal, but it is an
arm-level surface contrast only: v1 differs from v2.1 in SQL access, the
fail-closed ledger/pre-pass, and pixel access simultaneously, so the result
does not allocate the delta among those components.

Measurement limitation: the v1 `ApiArm` driver did not accumulate OpenAI usage
objects for these 90 rows. Its zero token fields are therefore missing telemetry,
not zero cost; the API-cost table omits the v1 row rather than reporting a false
$0.00. The driver is patched for future runs, but exact v1 GLM token cost is not
recoverable from the committed episodes. Reversal clause: if exact provider-side
usage is later obtained, the cost table may be amended from that artifact; no
paper capability or loss number depends on the missing cost telemetry.

## D042 — anti-leakage harness correction and book-side deterministic floor (2026-11-29)

The v1/v2 agent-visible filesystem now excludes `world.json` as well as
`truth/` and `defects.json`; prior v1 and `agent_v1+glm-flash` rows that read
`world.json` are therefore leak-contaminated telemetry and must be replaced or
explicitly labeled before confirmatory use. Path containment now uses
`Path.is_relative_to`, and scan document identifiers reject path separators.
The CLI revenue fallback reads `receita_bruta_periodo` before the legacy key.

The scorer retains the historical permissive matcher by default for artifact
comparability, but now exposes `strict=True` exact record/key matching so
sensitivity analysis can distinguish substantive matches from accidental
substring/key-only citations.

New committed deterministic floors `malha_rules_book4` and `ocr_rules_book4`
implement four visible-artifact auditor checks (personal-expense markers,
December transitory-account parking, document-versus-recognition-month cutoff,
and PIS/COFINS credit on non-creditable input CFOPs) without reading
`defects.json` or truth artifacts. Their first locked-pool regeneration covers
90/90 noise×seed cells for each arm. Reversal clause: these are floors, not
oracle replacements; any future world-generator change must revalidate them
against the locked pool and report both permissive and strict scoring.

## D043 — corrected interpretation: strong floor beats all measured agents (2026-11-29)

After D042, generated tables now include `malha_rules_book4` and
`ocr_rules_book4`. The combined `ocr_rules_book4` floor prices at R$108/R$1,858/
R$4,937 across clean/mild/noisy scan regimes versus R$5,699/R$6,447/R$5,986 for
`agent_v2_vlm+glm-flash`. Paired floor-minus-agent bootstrap intervals exclude
zero against the agent on clean and mild scans and cross zero on noisy scans
while remaining numerically favorable to the floor. The paper therefore retracts
any reading that v2.1 agents exceed strong deterministic automation. H1/H3 are
retained only as comparisons against the originally registered `malha_rules` and
naive `ocr_rules` floors; the corrected claim is gap closure, not floor reversal.

The pre-D042 exposure of `world.json` makes legacy v1 and `agent_v1` rows
exploratory. A post-patch `agent_v1+glm-flash` clean rerun and completion of the
`agent_v2_fixed+glm-flash` clean/mild same-model control cells were launched in
separate resume-safe outputs/processes. Reversal clause: if those rows complete,
the paper/tables must be regenerated before arXiv submission; until then, leak-free
v1 architecture contrast and clean/mild same-model fixed-text control remain open
measurements, not evidence.

## D044 — strict-citation sensitivity exposed, not yet headline scoring (2026-11-29)

`score(..., strict=True)` now requires exact record and exact key matching when the
anchor names a key. `scripts/build_v2_tables.py` exposes a generated strict
neutral/R$250 sensitivity grid in `results/v2/analysis.json`. This is a sensitivity
artifact, not a retroactive change to the primary scoring path: primary tables remain
on the pre-registered permissive matcher for comparability, while future pre-registrations
should choose strict or permissive matching before measurement. Current strict-grid
values must be interpreted only alongside per-class diagnostics because legacy citations
often use looser key formatting than exact equality.

## D045 — future 8B harness guards and local artifact hygiene (2026-11-29)

Future 8B measurement code now makes historically implicit failure modes explicit:
`mlx_gate_probe.py` applies the same template-prefill parsing correction as the
fixed eval/GRPO harness; `mlx_eval.py` exposes `--use-tools`/`--no-use-tools`,
records `use_tools` in rows, and warns when the historical asymmetric default is
used; `mlx_sft.py` writes `training/mlx_truncation_report.json` and refuses to
train when zero `flag_finding` or `submit` calls are inside the configured
training window. These are forward-looking guards only; they do not retroactively
repair the diagnostic-only status of the completed SFT/GRPO artifacts.

The dirty reward-scaling-bug GRPO report was preserved as
`training/grpo_report_reward_scaling_bug_full.json`; the tracked `grpo_report.json`
and pre-correction adapter path were restored, and the final corrected adapter
weights are ignored as local binary artifacts rather than committed. Reversal
clause: a future release may publish corrected adapter weights through Hugging Face
or another artifact store with hashes, but not by silently rewriting measurement
artifacts in git.

## D046 — forward SPED renderer correction; measured pool remains pre-correction (2026-11-29)

The renderer now fixes several statutory-semantic errors in newly generated worlds:
SPED block-opening indicators use `0` for blocks with data and `1` for empty blocks;
A100/C100 operation direction uses input/acquisition `0` and output/supply `1`;
Lucro Real EFD-Contribuições uses non-cumulative `COD_INC_TRIB=1` with inapplicable
`IND_REG_CUM` blank; outbound C170/A170 rows use output CST `01` with nonzero
non-cumulative PIS/COFINS bases/rates while input rows retain creditable `50` or
non-creditable `70`; NF-e XML emitter/recipient now follow document direction; and
block-9 `9900` counts include the control records themselves. Regression tests
cover these semantics. Future `world.json` manifests no longer include defect-class
metadata in `truth_fields`.

These fixes are forward-looking and do **not** rewrite the committed locked pool or
the already measured v2.1 episodes. Those measurements therefore remain results on
the pre-correction synthetic filings. A confirmatory regeneration of worlds and
rerun of all arms is required before treating the corrected renderer as part of the
measured evidence. Remaining known statutory approximations include the annual
single-file EFD-Contribuições representation rather than monthly filings, exact
layout-version selection, and the deliberately non-schema-valid minimal NF-e XML.
Reversal clause: if a regenerated pool changes any measured contrast, the paper must
report regenerated-pool results as the primary evidence and retain the current rows
only as historical exploratory artifacts.

## D047 — within-world spread and incomplete-cell coverage exposed (2026-11-29)

`scripts/build_v2_tables.py` now writes `within_world_spread_neutral_r250` to
`results/v2/analysis.json`: for every arm×noise cell, mean/median/maximum
episode-level SD and mean episode range before world averaging. The paper also
states explicitly that provider error rows are excluded rather than imputed and
quantifies the incomplete pre-fix Gemini cells (177 noisy-scan error rows, clean
seed 512 absent, noisy seeds 513–516 below k=3). These additions correct analysis
transparency only; they do not alter the primary complete v2.1 deepseek/GLM cells.
Reversal clause: if missing provider episodes are later recovered, rows must be
appended as raw episodes and tables regenerated rather than editing these coverage
statements retroactively.

## D048 — public lightweight prereg-v2 tag pushed (2026-11-29)

The existing lightweight local tag `prereg-v2` at `9de307d0` was pushed to the
public remote without rewriting it. This improves inspectability but does not
upgrade it to a signed, annotated, timestamped, or immutable-archive registration.
The paper must continue to describe v2 registration provenance as lightweight.
Reversal clause: a future signed/annotated tag or immutable archive may be added,
but the lightweight tag and its limitations must remain disclosed.

## D049 — adversarial-review correction batch: polarity-independent floor, strict-anchor alias, scan-inventory confound, citation stuffing (2026-11-30)

A post-correction adversarial review found four additional measurement-integrity
issues. First, `ocr_rules_book4` originally depended on the legacy pool's reversed
`IND_OPER` polarity. The floor now infers sale/purchase direction from ledger posting
narration instead, making it polarity-independent; its means on the committed legacy
pool remain unchanged (clean R$108.33, mild R$1,858.28, noisy R$4,937.26), and a
regression test shows exact recovery of cutoff/ineligible-credit defects on a world
generated by the corrected renderer. Second, strict scoring now treats same-key
I200/I250 parent/child lançamento citations as equivalent only for strict sensitivity,
because legacy defect anchors and verifier citations disagree about that record level;
this does not loosen exact matching for unrelated records or keys. Third, the scan
inventory is confounded: defect-carrying scans are appended to the baseline scan plan,
so scan-presence/shape can cue defect existence independently of pixels. The paper now
labels scan-modality results exploratory until the scan plan is defect-independent and
cells are rerun. Fourth, citation stuffing is now measured explicitly in
`results/v2/citation_stuffing.json`; `analysis.json` additionally reports cap-3/cap-1
citation sensitivity and citations-per-finding telemetry. These corrections improve
honesty and forward robustness but do not convert v2.1 post-hoc separations into
confirmatory H1/H3 evidence. Reversal clause: a regenerated defect-independent scan
pool and pre-registered rerun may replace the exploratory scan conclusions, but the
legacy-pool rows must remain archived rather than rewritten.

## D050 — post-D042 leak-free agent_v1 rerun integrated (2026-11-30)

The post-D042 `agent_v1+glm-flash` clean locked-pool rerun completed 90/90 episodes
(seeds 501–530 × 3). Raw output `results/v2/episodes_v21_leakfree.jsonl` is retained
as provider/error measurement history; `scripts/filter_v21_leakfree.py` curated the
successful rows into `results/v2/episodes_v21_leakfree_curated.jsonl` and renamed the
arm to `agent_v1_postd042+glm-flash` so pre-D042 leak-exposed rows cannot be averaged
with leak-free rows. Post-D042 trajectories are stored with the `_postd042` arm label;
the overwrite collision with historical pre-D042 trajectory filenames was corrected and
the historical tracked trajectories restored.

Canonical rescoring now includes 2,181 scored rows. The leak-free legacy v1 surface
prices at R$35,155/world on clean versus R$5,699 for `agent_v2_vlm+glm-flash`; the
paired v1-minus-v2 contrast is +R$29,456 [+22,907, +36,019] in v2.1's favour. This is
a same-model surface comparison, not a causal decomposition of SQL, ledger, and pixel
effects. Pre-D042 v1 rows remain in tables only as leak-exposed measurement history.
Reversal clause: if a future arm decomposes SQL/ledger/pixel factors independently,
that factorial evidence should supersede causal language but not rewrite these rows.

## D051 — generator version bumped after renderer/pool-semantics corrections (2026-11-30)

`GEN_VERSION` is now `2.1` for newly generated worlds. The committed locked measurement
pool remains legacy `2.0`; this is intentional and preserves the distinction between
pre-D046 measured artifacts and worlds generated after the SPED renderer/control-flow
corrections. Any future regenerated pool must record `gen_version=2.1` or later and
must not be mixed with legacy rows without explicit labelling. Reversal clause: if a
further generator-affecting correction lands before regeneration, bump the version
again rather than reusing `2.1`.

## D052 — complete fixed+glm control, scan-inventory artifact, and provenance corrections (2026-11-30)

The missing same-model `agent_v2_fixed+glm-flash` control cells completed: 90/90
locked episodes in each of `clean`, `mild_scan`, and `noisy_scan`. The clean/mild
episodes were generated in disjoint seed shards and merged into
`results/v2/episodes_v21.jsonl` with duplicate-key protection; temporary shard files
were removed after merge. Canonical rescoring now covers 2,329 scored rows. The
completed fixed+glm means are R$9,675/R$9,567/R$7,733 across clean/mild/noisy. The
pre-existing noisy-scan scan-slice contrast is unchanged in substance: pixel vision
remains lower-loss by R$2,163 [+157, +5,465] on the scan-class slice, still exploratory
under the scan-inventory caveat.

`results/v2/scan_inventory_shape.json` now records the shape confound directly:
locked-pool worlds with zero, one, or two scan-class defects average 19.27, 20.0,
and 22.0 visible scan PNGs respectively. Future episode rows written by
`scripts/run_v2_ablation.py` also carry manifest provenance (`gen_version`,
`scan_noise`, `ocr_backend`); existing rows were not retroactively edited.

Correction to D048's wording: the `prereg-v2` lightweight tag was pushed to the
development remote, but that repository remains private, so the tag is not publicly
inspectable by arXiv readers. The paper now describes that limitation explicitly and
relies on the public artifact bundle only for the frozen registration text, not as
retroactive proof of tag timing. Reversal clause: if the development repository or a
signed immutable registration archive becomes public, the provenance statement may be
strengthened, but the lightweight-tag history must not be rewritten.

## D053 — generator 2.2, prereg-v3 freeze, and the integration choices made at the freeze (2026-11-30)

`GEN_VERSION` is now `2.2` (`docs/V22_GENERATOR.md`): the scan plan is a fixed
inventory of 20 scans (4 receipts, 8 DANFEs, 4 NFS-e, 4 canhotos) decided before
defect injection from a seed-only RNG; scan-class defects re-skin a planned scan and
never append one; injector order is book classes, then scan classes; `world.json`
gains `lexical_profile`, `scan_inventory` and `ocr_backend_used`; the economy tops up
service documents so the inventory is always satisfiable. `lexical_profile="subtle"`
rewrites the evidence wording of four classes from `src/malha/forge/lexicon.py`
without changing the 19-class schema, anchors or priced params. Registered seed
ranges are 601–660 (confirmatory, overt) and 701–730 (subtle); the stratified defect
lists are `results/v22/design/*.json`. `CONTRACTS.md` is not edited: its 15-class
table and seed list describe v1, and this entry is the record of the additions.

`PRE-REGISTRATION-V3.md` is frozen at the commit tagged `prereg-v3`; hashes are in
`results/v22/prereg_v3_provenance.json`. Choices made at the freeze that the draft
left open:

- **Hybrid pre-pass is `ocr_rules_book4`**, not `malha_rules_book4`.
  `AuditoriaEnvV2` accepts `prepass=`; the hybrid driver uses `SYSTEM_V2_BOOK4`
  (`SYSTEM_V2` plus one paragraph). With the stronger pre-pass, H1 measures what the
  agent adds over the floor net of its false positives, rather than mixing that with
  the floor's own scan rules.
- **Subtle oracle gate.** `oracle.agreement(..., lexical_profile="subtle")` routes
  the four lexical classes through a lookup in the lexical bank; the overt paths are
  unchanged. It is a rendering check that shares its vocabulary with the injector.
- **Noisy worlds fail closed without Tesseract.** The generator raises
  `OcrBackendError` instead of silently writing perfect-layout OCR under a noisy
  label (the legacy pool's manifests record the requested backend, not the one
  used). OCR cache rows now carry the real binary version; `MALHA_TESSERACT_CMD`
  selects the binary; registered slices require major version 5. The VM also has a
  system Tesseract 4.1.1 on PATH, installed during this work, which must not be used
  for the registered pools.
- **H4 has no equivalence margin.** The draft's ±R$500 had no artifact behind it; H4
  is a two-sided difference test of `_deskew` against the same-binary `_reocr`.
- **Scorer.** Primary scoring stays the v2 default for continuity; a hypothesis is
  called supported only if the decision also holds under strict citations capped at
  three per finding.
- **Arms added after `prereg-v2`**: `ocr_rules_book4_deskew`, `ocr_rules_book4_vlm`,
  `ocr_rules_book4_reocr` (and non-book4 twins), `agent_v2_vlm_book4`. On the legacy
  pool they are post hoc and exploratory; on the 2.2 pools they are registered.

Not resolved here: a rerun of `malha_rules` on legacy seed 501 (clean) was reported
not to reproduce the committed row in `results/v2/episodes_scripted.jsonl`. Until the
cause is known, no legacy scripted floor is rerun into `results/v2/`.

Reversal clause: if the hybrid is later run with another pre-pass, if the subtle gate
is replaced by an independently written check, or if a pool is generated with a
Tesseract build other than 5.x, the affected rows are exploratory and labelled so;
the frozen text and the tagged commit are not rewritten.

## D054 — v2.2 integration: failed oracle guard, incomplete agent cells, and the registered analysis as built (2026-11-30)

Post-freeze entry. `PRE-REGISTRATION-V3.md` and the tagged commit are unchanged.
Every figure named here is a field of a generated artifact; the artifact is cited
instead of the value wherever a value could go stale.

- **Guard §6.1 fails on the confirmatory pool.** `results/v22/design/oracle_gate_confirmatory.json`
  has `pass: false`: two injected `j100_vs_i155_break` defects (seeds 635 and 647) sit
  on aggregate J100 rows that the oracle's leaf-row invariant does not check
  (`results/v22/generation_reports/pool_gates_static.json`, `j100_diagnostic`). The
  oracle, the engine, the seeds and the pool were **not** changed. Consequence, as
  frozen §6 states it: every claim on the confirmatory pool is reported as
  **exploratory**, including H1–H4 and the confirmatory half of H5. The subtle
  pool's gate passes. `scripts/build_v22_registered.py` reads the gate files and
  applies this mechanically; it also reports each contrast with the two worlds
  removed, labelled post hoc. No deterministic arm can find those two defects, so
  they are priced as misses for every engine-based arm.
- **Agent cells are incomplete (provider quota).** The shared provider key hit its
  usage window during the confirmatory `noisy_scan` runs. World counts per cell are
  in `results/v22/analysis.json` (`pools.v22.cells`) and the unresolved cells in
  `results/v22/episodes_v22.jsonl.manifest.json` (`unresolved_errors`). Under §7 a
  contrast with more than 3 of 60 worlds lost for an arm is exploratory; the script
  counts lost worlds per arm and labels the contrast. The H5 cells (text agent on
  `clean`, both slices), the subtle `noisy_scan` agent cells and the legacy hybrid
  cell were never started: H5 is **untested**, and no branch of it is reported.
- **Seed 621, `agent_v2_vlm+glm-flash`.** The episode ended on a model-emitted
  invalid action kind and the runner stored an `error_kind: fatal` row. That is not
  a provider error. Ruling: in the current analysis the world is a lost world for
  that arm. If a later resume retries it, the retry is reported as a retry after a
  model-caused failure, and the contrast is shown both with and without that world.
- **Registered analysis lives in `scripts/build_v22_registered.py`.** The freeze
  handoff recorded that `scripts/build_v22_tables.py` applied Holm over every
  contrast in a pool × noise cell and ignored the `pool`, `noise`, `slice` and
  `companion` fields of `results/v22/prereg_v3_contrasts.json`. The new script
  tests each hypothesis only in its registered cell, Holm-corrects H2–H5 as one
  family of four (a hypothesis without data keeps its slot), applies the
  `strict_cap3` robustness rule, H5's two-pool condition, the §7 completeness
  limit and the §6 guards. `build_v22_tables.py` now marks a contrast `registered`
  only in its registered cell; its per-cell Holm value is renamed
  `perm_p_holm_cell` and is descriptive. Contrasts are computed over worlds where
  both arms have an episode (`--allow-incomplete`), as §7 prescribes, with the
  world count printed in every table.
- **Post hoc contrasts.** `results/v22/analysis_contrasts.json` is the frozen
  contrast list followed by eleven unregistered contrasts (floor vs each agent,
  VLM-OCR floor vs Tesseract and deskew floors, binary drift, pre-pass ablation).
  They are labelled post hoc in every table.
- **Shard layout.** Lanes wrote to `results/v22/{floor_shards,vlm_ocr_shards,glm_agent_shards,frontier_shards}`
  rather than the campaign's `results/v22/shards`. `scripts/integrate_v22.py merge`
  maps pool tags, drops re-scored copies of reference arms after checking they are
  identical to the in-world rows, and ingests a `_vlm` row only from a cell whose
  transcript cache it recounts as complete
  (`results/v22/merged/INTEGRATION_CHECKS.json`). Three VLM-OCR cells are
  incomplete and their arms are reported as not run.
- **Non-registered lane.** `agent_v2_ledger+deepseek` (text-only, non-flash) stopped
  on the same quota below its own completeness rule
  (`results/v22/frontier_shards/SPEC.md`). It is kept in a separate episode file,
  never pooled, and no reading is drawn. No closed-lab frontier model was run and
  `agent_v2_sql+deepseek` has no rows, so `prereg-v2` H2 remains untested.
- **Row field.** `ocr_backend` on runner rows copies the requested backend from
  `world.json`; guard §6.5 is read from `ocr_backend_observed` and the pool
  manifests' `tesseract_versions`.
- **Legacy stored scores.** Ten rows of `results/v2/episodes_scripted.jsonl` carry a
  stored `fp`/`neutral_loss` that the current scorer does not reproduce from the
  same findings (`results/v22/floor_shards/FLOOR_SUMMARY.json`, `legacy_crosscheck`).
  The file is not rewritten; all v2.2 tables rescore from findings, and the legacy
  floor rows in the v2.2 tables come from the rerun in `results/v22/floor_shards`.
- **Not committed.** OCR/VLM transcript caches and agent trajectories stay on the
  VM (`.gitignore`); episode files, usage logs, summaries and manifests are
  committed. The 270 worlds are regenerable from the design files and checked
  against `POOL_MANIFEST.json`.

Reversal clause: when the missing episodes are run, `scripts/integrate_v22.py merge`,
`build_v22_tables.py`, `build_v22_registered.py` and `build_v22_paper.py` are rerun
and every table, verdict sentence and figure is regenerated; a verdict that changes
is reported as changed, with this entry kept. If a dated entry later adds an
aggregate-row check to the oracle gate, it is a post-freeze guard change and the
confirmatory-pool claims stay labelled as decided under the gate that failed.

## D055 — hygiene: provider workspace ids and machine paths redacted; VLM transcripts of complete cells committed (2026-11-30)

Post-freeze entry. No frozen file, no file under `src/` or `tests/`, and no
score, finding, row or token count is changed by anything below.

- **Workspace ids.** Quota errors returned by the provider embed a console URL
  with the account's workspace id, and the runner stored the string verbatim in
  error rows. `scripts/scrub_provider_ids.py` replaced every such id in tracked
  files with `wrk_REDACTED` and rewrote absolute machine paths in committed logs
  as repo-relative. Counts, the list of files and each file's digest before and
  after are in `results/v22/hygiene/scrub_manifest.json`.
- **Digest pins.** Manifests that pin the SHA-256 of a scrubbed file
  (`results/v22/analysis.json`, the two `episodes_*.jsonl.manifest.json`,
  `results/v22/frontier_shards/analysis.json`) had the pin replaced by the digest
  of the scrubbed file. Two of the scrubbed files are pre-v2.2 artifacts
  (`results/v2/episodes_v21.jsonl`, `results/v2/episodes_v21_leakfree.jsonl`);
  a digest of either quoted outside this repository refers to the unredacted
  bytes and will no longer match.
- **Not removed.** The ids remain in this repository's history (baseline commit
  and the v2.2 lane commits). History is not rewritten because that would change
  the `prereg-v3` commit hash. Publishing the history publishes the ids; a
  release that must not carry them has to be an export of the tree, not a push
  of these commits. The runner (`src/`, frozen at the tag) still stores provider
  error strings verbatim, so new error rows must be scrubbed before they are
  committed; `make privacy-gate` now runs `scrub_provider_ids.py --check` and
  fails on any tracked occurrence.
- **VLM transcripts.** This supersedes the "Not committed" item of D054 for one
  class of file. Tesseract caches are regenerable and stay untracked. VLM
  transcripts are provider output and cannot be regenerated, so the transcripts
  of the three complete cells are now tracked: `confirmatory/noisy_scan`,
  `subtle/mild_scan` (`results/v22/vlm_ocr_shards/cache/`) and
  `legacy_v21/mild_scan` (`results/v2/vlm_ocr/cache/`). Each row carries the
  SHA-256 of the scan image it transcribed. In a fresh clone with the pool worlds
  in place, `scripts/run_vlm_ocr_floor.py eval --arms ocr_rules_book4_vlm,ocr_rules_vlm`
  rewrites the three committed `episodes_*.jsonl` files byte-for-byte with no
  provider call. What this does and does not give: the *scoring* of the VLM
  floor is reproducible from the repository; the *transcription* is not — it
  is one run of a hosted model that may change or disappear, and a rerun is not
  expected to return the same text. The three incomplete VLM cells
  (`confirmatory/mild_scan`, `subtle/noisy_scan`, `legacy_v21/noisy_scan`) have
  partial or no transcripts; those stay on the VM and their arms stay "not run".
  Agent trajectories remain uncommitted.

Reversal clause: if an incomplete cell is completed, its transcripts are
committed under the same rule and the `.gitignore` line for that cell is removed.
If the transcripts must be withdrawn (provider terms), the three cells' `_vlm`
rows are relabelled as not reproducible from the repository, with this entry kept.

## D056 — v2.2 closure: post hoc analysis, the fate of the failed oracle guard, v2.1 non-replication, and what the contract gained (2026-11-30)

Post-freeze entry. `PRE-REGISTRATION-V3.md`, `results/v22/prereg_v3_contrasts.json`,
`CONTRACTS.md`, `taxonomy.json` and every file under `src/` are unchanged from the
`prereg-v3` commit. No measured row and no registered reading changed:
`results/v22/registered_analysis.json` and `results/v22/episodes_v22.jsonl` are
byte-identical before and after this entry's work. Figures are cited by artifact
field, not typed.

- **The regenerated pool stays exploratory. This is final for seeds 601–660.**
  Guard §6.1 failed (D054). Three ways forward were considered.
  (a) *Amend the oracle to check aggregate J100 rows and re-gate the same pool.*
  Rejected. It is a guard change made after the outcomes were read, and D054's
  reversal clause already rules that such a change leaves these claims "decided
  under the gate that failed". The oracle also lives under `src/`, frozen at the tag.
  (b) *Drop seeds 635 and 647 and call the remaining 58 worlds confirmatory.*
  Rejected. Frozen §2 locks the seed list and allows no replacement seeds, and
  choosing the kept worlds after seeing the gate is selection; the two-worlds-removed
  contrasts stay in `registered_analysis.json` labelled post hoc.
  (c) *A new registration (`prereg-v4`) on a new seed range.* This is the only valid
  route to a confirmatory result. It is **not opened here**: there is no measurement
  capacity to run it (the provider window that stopped v2.2 is still closed at the
  time of this entry), and a tag without a runnable plan would be an empty
  registration. If it is opened later it must, before any world of the new range is
  generated: fix the aggregate-row oracle check in a dated entry and show the gate
  at 100% on a smoke range; register seeds disjoint from 501–530, 601–660 and
  701–730; keep the fixed inventory; register the strongest floors measured here
  (`ocr_rules_book4_deskew`, `ocr_rules_book4_vlm`) as the H1 comparators, not only
  `ocr_rules_book4`; state a completeness budget the provider quota can meet; and
  be pushed to a public remote before generation so the tag is an inspectable
  timestamp, which `prereg-v2` and `prereg-v3` are not.
  Consequence for wording everywhere: seeds 601–660 are "the regenerated pool".
  "Confirmatory" appears only as that pool's registered name in generated tables.
- **Completing the missing cells does not change the status.** If the 13 missing
  `noisy_scan` agent episodes or the H5 cells are run later, D054's reversal clause
  applies (rebuild, report any changed verdict as changed), the seed-621 rule
  applies, and the readings remain exploratory because of the guard. A registered
  H1 verdict that moves to "supported" is not a headline: the post hoc floor table
  (`results/v22/analysis_posthoc.json`, `floor_vs_agent`) has two no-agent pipelines
  cheaper than the hybrid on the same worlds.
- **v2.1 non-replication fires §10 and D046's reversal clause.** On the regenerated
  pool under `noisy_scan` some legacy contrasts changed sign: the entries of
  `results/v22/analysis_posthoc.json`, `replication_v21`, with `sign_changed: true`
  (`ocr_rules` minus each non-hybrid agent, and the text-minus-pixel contrast on
  the scan slice and on all classes). For those
  contrasts the regenerated rows are primary and the legacy rows are historical.
  The wording is "did not replicate, with the cells incomplete", not "reversed":
  no regenerated interval excludes zero in the opposite direction. The pool
  difference for the two `ocr_rules` contrasts is a two-sample bootstrap in the
  same artifact. README, `CITATION.cff`, `.zenodo.json` and the paper's abstract,
  results note, limitations and conclusion now say so.
- **Post hoc analysis added after the verdicts were first read.**
  `results/v22/analysis_contrasts.json` is generated by
  `scripts/build_v22_contrasts.py`: the registered block is verbatim; the post hoc
  list grows from the eleven of D054 to the entries with `registered: false` in the file
  (v2.1 replication and floor-comparison groups added). The unregistered duplicate
  of the H5 pair listed in D054 is removed: it overwrote H5's entry in
  `analysis.json` (registered verdicts were not affected; they come from
  `build_v22_registered.py`). `scripts/build_v22_posthoc.py` writes
  `results/v22/analysis_posthoc.json`: per-world sign counts and TP/FP counts for the
  registered pairs, each agent against every floor, the v2.1 replication table,
  completeness, bounds for unrun worlds (a bound, never an imputed value; no interval
  uses it), and cost. `paper/build_v22_prose.py` writes the macros the paper's
  hand-written v2.2 prose uses and asserts its recomputation of H1–H4 equals the
  registered artifact; `tests/test_v22_analysis_scripts.py` checks that it, the
  post hoc artifact, the README's v2.2 section and the generated summary agree.
  The descriptive per-cell Holm family in `analysis.json` (`perm_p_holm_cell`) grew
  with the list; no table prints it and no decision uses it. Everything in this
  item is post hoc and labelled so wherever it is printed.
- **Paper.** The v2.2 section is retitled as an exploratory, incomplete rerun; the
  "three regimes" framing and the regime-boundary figure are removed from the paper
  (the generator still writes the figure file; it has agent data in one cell). The
  abstract withdraws the two legacy scan readings as general claims.
- **Merge manifests.** The two `episodes_*.jsonl.manifest.json` files are now exactly
  what `scripts/integrate_v22.py merge` writes from the scrubbed shards. They differ
  from the D055 versions only in the tail of quoted provider error strings (the
  runner truncates the string at a fixed length, so the redacted URL keeps two more
  characters of its path). No row, count or digest of an episode file moved.
- **What the contract gained (CONTRACTS.md is not edited).** As in D053, this entry
  is the record. Arms added by `prereg-v3` and measured in v2.2:
  `malha_rules_book4`, `ocr_rules_book4_reocr`, `ocr_rules_reocr`,
  `ocr_rules_book4_deskew`, `ocr_rules_deskew`, `ocr_rules_book4_vlm`,
  `ocr_rules_vlm`, and the hybrid `agent_v2_vlm_book4+<model>`. Episode-row fields
  added by the v2.2 runner: `pool`, `gen_version`, `scan_noise`, `ocr_backend`
  (requested), `ocr_backend_observed`, `ocr_cache`, `prepass`, `runner_version`,
  `n_scans`, `world_signature`. Pools: `legacy_v2` (501–530, gen 2.0), `v22`
  (601–660), `v22_subtle` (701–730); rows of different pools are never pooled.
  New generated artifacts under `results/v22/`: `analysis.json`,
  `registered_analysis.json`, `analysis_posthoc.json`, `analysis_contrasts.json`,
  `cost_summary.json`, `SUMMARY.md`, `tables/`. The CONTRACTS base-model list
  (deepseek, gemini) and scripted-floor list describe v1 and are superseded for
  v2.x by the decision entries from D037 onward.
- **Measurement state at this entry.** No episode or transcript was added after the
  D054 snapshot. The cells still missing, with reasons and seeds, are in
  `results/v22/analysis_posthoc.json` (`completeness`) and
  `results/v22/tables/v22_completeness.tex`. A resume script
  (`results/v22/continuation/continue.py`) exists for them; it has made no model
  call.
- **Not done.** `scripts/package_arxiv.py` was not rerun and nothing was deposited or
  pushed: `.zenodo.json` and `CITATION.cff` describe this working tree. The
  workspace ids of D055 remain in git history. `paper/figures/fig1_pipeline.pdf`
  still draws the v1 surface. False positives of the agent arms were not audited by
  hand, so the possibility that some are reasonable flags on synthetic texture is
  open.

Reversal clause: a `prereg-v4` under the conditions above supersedes this entry's
"not opened" for its own pool only; seeds 601–660 stay exploratory in every case.
If the post hoc scripts are withdrawn, delete `build_v22_contrasts.py`,
`build_v22_posthoc.py` and `paper/build_v22_prose.py`, restore the D054 contrast
list, and remove the paper paragraphs that use the `\vtt` macros; the registered
artifacts are unaffected either way.


## D057 — v2.2 measurement completed: resumed cells merged, H5 read, two retried worlds shown both ways, rebuild no longer needs the pool worlds (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or
`results/v22/prereg_v3_contrasts.json`, and no earlier entry of this file. The
registered contrast list, scorer, bootstrap and decision rules are the ones of
D054. Every number below is a pointer to a generated artifact; none is restated
here beyond the verdict words.

- **What was run.** The provider usage window reopened and
  `results/v22/continuation/continue.py` completed the cells D054 left open
  (`results/v22/continuation/STATUS.json`, state `complete`, zero missing
  episodes): the remaining worlds of the three `noisy_scan` agent cells on the
  regenerated pool, the text agent under `clean` on that pool (the H5 companion
  cell), the text agent under `clean` on the subtle slice (the H5 cell), and the
  VLM transcripts of `legacy_v21/noisy_scan`. The second window is about four
  hours after the first; the model alias and prompt are the same, the provider's
  serving state between windows is not observable. The H5 cells were run after
  the H1–H4 readings had been seen; their arms, cells, slice, scorer and decision
  rule were fixed at `prereg-v3` and are applied unchanged.
- **Merge.** `scripts/merge_v22_shards.py` (unchanged since the tag) merged the
  new shards with zero conflicts, duplicates, provenance problems or unresolved
  errors in `results/v22/episodes_v22.jsonl` (see its `.manifest.json`).
- **Completeness rule (registration §7).** Every registered cell now has one
  successful episode for every world, so no hypothesis is exploratory for
  incompleteness any more. Every hypothesis is still exploratory, for the reason
  of D054/D056 alone: guard 6.1 failed on the pool registered as confirmatory.
  H5's own pool passes its guards; its companion condition is measured on the
  failed pool, and `build_v22_registered.py` therefore reports H5 as exploratory.
  That rule is the script's as built at D054 and is not relaxed here.
- **Verdicts, before and after** (`results/v22/registered_analysis.json`; the
  earlier values are in the D054/D056 commits of the same file). H1: not
  resolved, unchanged in word, now on all worlds. H2: supported, unchanged. H3:
  not resolved, unchanged. H4: unchanged (floors only). **H5: from "not run" to
  "supported"**, exploratory. This is a changed verdict under D054's reversal
  clause and is reported as one. What it licenses is bounded by registration
  §9.2: the floors' keyword lists were frozen before the subtle wording bank was
  written; a rule written against that lexicon (the oracle is one) recovers every
  injected defect of the slice. The paper and README say so next to the number,
  and also print the per-world split, the true/false positive counts of both
  arms and the false-positive price at which the mean advantage ends
  (`analysis_posthoc.json`, `registered_per_world.H5`). The agent's false
  positives were not audited by hand. Per D056, no verdict on this pool is a
  confirmatory headline, and that includes H5.
- **Seed 621 (D054's rule).** The resume retried world 621 of
  `agent_v2_vlm+glm-flash` and the retry succeeded. It is a retry after a
  model-caused failure (the first attempt ended on an action the model emitted
  that failed validation), not a provider error. The world stays in the
  registered contrasts, and H2 and H3 are reported with and without it:
  `registered_analysis.json` → `hypotheses.H2.retry_sensitivity`,
  `hypotheses.H3.retry_sensitivity`; printed in `results/v22/SUMMARY.md`
  ("Completeness and retries"), `paper/tables/v22_verdicts.tex` and the paper's
  limitations paragraph. No decision differs without the world.
- **Seed 601 (new disclosure, same treatment).** World 601 of the hybrid
  `agent_v2_vlm_book4+glm-flash` also has an error row followed by a success:
  the first attempt died on a missing Python module in the runner environment
  before any model call, and the original lane reran it minutes later. It was
  already among the worlds counted at D054 and was not disclosed there. It is
  now listed with seed 621 and H1 is reported with and without it
  (`hypotheses.H1.retry_sensitivity`). No decision differs.
- **How retries are found.** `scripts/integrate_v22.py merge` lists every cell
  whose merged success follows an error row with `error_kind` other than `quota`
  or `transient` (`results/v22/merged/INTEGRATION_CHECKS.json`,
  `retried_after_non_provider_error`: error type and timestamps only, no error
  text). `scripts/build_v22_registered.py` adds a post hoc `retry_sensitivity`
  block to each hypothesis one of whose arms has such a world. The registered
  point estimate, interval and decision are computed exactly as before, with the
  world included.
- **Rebuild without the pool worlds.** `scripts/rebuild_v22.sh` used to need the
  generated worlds on disk only to list each world's scan documents for the
  transcript completeness count; in a clone that listing was empty and the merge
  dropped the transcript-floor rows. The lists are now committed in
  `results/v22/merged/SCAN_INVENTORY.json` (written by
  `integrate_v22.py inventory` from the worlds). With worlds on disk they are
  used and must equal the inventory; without them the inventory is used; a cell
  with neither is fatal. The completeness rule itself (every listed scan has a
  non-empty transcript with no error status) is unchanged.
- **Transcripts.** Under D055's reversal clause the completed
  `legacy_v21/noisy_scan` transcripts are committed and their `.gitignore` line
  is removed. This entry also supersedes D055's "incomplete cells stay on the
  VM" for the two cells that remain partial (`confirmatory/mild_scan`,
  `subtle/noisy_scan`): their partial transcripts are committed so that the
  counts in `v22_completeness.tex` can be recomputed from a clone. They feed no
  arm; a cell's rows are ingested only when the cell is complete.
- **Generated-text changes.** `scripts/build_v22_paper.py`: the summary's closing
  sentence about incomplete cells was a fixed string and is replaced by a
  generated "Completeness and retries" section; the verdict sentences gain the
  companion-cell reading and the retry reading; a new post hoc table
  `v22_floor_matrix_subtle.tex` lists every floor against the text agent on the
  subtle slice. `paper/build_v22_prose.py` writes H5 and retry macros and stops
  if a decision differs without a retried world.
- **Still not run.** Agent arms on the subtle slice under scan noise; the hybrid
  on the subtle slice and on the legacy pool; the non-flash lane (below its
  completeness rule, no reading); VLM transcripts of the two partial cells, so
  the transcript floor has no row there. A confirmatory test of any v2.2
  reading, H5 first, needs a new pool under a new registration (D056).
- **arXiv source package.** `scripts/package_arxiv.py` now stages `malha.tex`,
  `refs.bib` and only the table and figure files the uncommented source reads,
  adds the `.bbl`, writes a deterministic tarball and compiles it in an empty
  directory. On this VM the standalone compile was verified with tectonic only;
  the installed pdfLaTeX lacks `lmodern`, so the pdfLaTeX path arXiv uses was
  not exercised and the script says so when it runs. The tarball is not committed.
- **Not done.** Nothing was pushed or deposited. The workspace ids of D055
  remain in git history. `paper/figures/fig1_pipeline.pdf` still draws the v1
  surface.

Reversal clause: if a retried world is ruled inadmissible, drop its row from the
shard, rerun `scripts/rebuild_v22.sh`, and report the affected hypotheses at one
world fewer with this entry kept; the `retry_sensitivity` blocks already hold
those numbers. If the subtle bank is found to have been visible to the floors'
authors before the freeze, or the agent's false positives on the slice are
audited and repriced, H5 is rewritten with the audit and this entry kept. If the
committed partial transcripts must be withdrawn, restore the two `.gitignore`
lines; the completeness counts of those two cells then come from the VM only.
If `SCAN_INVENTORY.json` is withdrawn, the rebuild again requires the pool
worlds (`docs/V22_GENERATOR.md`) and fails loudly without them.


## D058 — H5 is reported by class: the registered reading stands, its margin is the date-format class, and it is not evidence about wording (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or
`results/v22/prereg_v3_contrasts.json`, and no earlier entry of this file. No
episode was run, rerun, dropped or rescored. The registered H5 contrast, its
interval, its decision and its exploratory status are exactly those of D057.
This entry corrects how D057, the paper, the README and the metadata described
that result, and adds reporting that the registration required and the first
complete build left out. Numbers are not repeated here; each bullet names the
artifact that holds them.

- **What was wrong.** D057 and the texts built on it said the text agent is
  cheaper than the frozen floors on the subtle-wording slice and qualified that
  only by the false-positive count, the sample and the freeze date of the rules.
  The paper called it the one place where an agent beats every deterministic
  floor and the regime where an agent could earn its cost. An adversarial review
  after D057 took the contrast apart by defect class and found that the margin
  is one class, `scan_cutoff_delivery`, and that this class is not a wording
  change at all. The description was therefore a claim about semantics resting
  on a date format.
- **What the registration already required.** `PRE-REGISTRATION-V3.md` section 8
  lists per-class recall and loss among the secondary analyses reported in full.
  Section 9.1 says `scan_cutoff_delivery` on the subtle profile is a date-format
  change, must be reported as its own row, and is excluded from any "semantic"
  aggregate, which covers `scan_personal_expense`, `scan_ineligible_credit_desc`
  and `expense_personal_mixed` only. Section 9.3 requires false positives on
  benign texture as a separate count per arm. The first complete build had no
  own row for the date-format class in the H5 reporting, no semantic aggregate,
  no `expense_personal_mixed` column in the subtle table and no texture count.
  These are omissions against the registration, not new analysis choices, and
  they are filled in now.
- **The artifact.** `scripts/build_v22_h5.py` writes
  `results/v22/h5_decomposition.json` from `results/v22/episodes_v22.jsonl` and
  `results/v22/registered_analysis.json`, through the same scoring function and
  the same paired bootstrap as the registered contrasts. It holds, for the H5
  cell: per class, the number of defects, the exposure per world, true and false
  positives of both arms, and the class's share of the registered difference
  (the shares are asserted to add up to the registered point estimate); the
  date-format class as its own group and the three semantic classes as the
  section 9.1 aggregate; the same classes on the companion cell; and the texture
  count for every arm and noise level of the slice.
- **What it shows, in words.** The floor's stamp pattern matches only the
  slashed date form, so the floor finds none of the date-format defects and the
  agent finds all of them; that class alone contributes more than the whole
  registered difference. On the three semantic classes the agent finds fewer
  than half of the defects, and what that recovers is smaller than what the
  agent loses on the classes that were not reworded, where its pre-pass is
  weaker than the strong floor's rules and its false positives are concentrated.
  With the original wording the agent finds the date-format class no better than
  on the subtle slice; the ranking inverts because the floor's pattern stops
  matching, not because the agent reads more. In the registration's own words
  for the outcome it did not expect, the agent mostly "did not read the
  semantics either".
- **Post hoc, and labelled so.** The following are not registered and were
  chosen after the result and the review were seen: the H5 contrast recomputed
  on class slices (the date-format class alone, every class but that one, the
  three semantic classes, the classes that were not reworded); the split of the
  30 worlds by whether they hold a date-format defect; the contrast without the
  date-format class across the six registered price cells and under
  `strict_cap3`. They carry `"status": "post_hoc"` in the artifact and "post
  hoc" in every table and sentence. By section 9.4 per-class contrasts on this
  slice are descriptive at 15 worlds per class. None of them is used to declare
  H5 supported or not: the registered reading is unchanged. They are used to say
  what the registered reading is evidence of.
- **Texture false positives: the count is registered, the operational
  definition is not.** Section 9.3 names the count but not how a false positive
  is tied to a texture item. The definition used: a false positive (as the
  scorer counts it) that cites a texture item, by scan file or ledger entry
  number; reported once restricted to the reworded class the item imitates and
  once for any class. Texture items are listed from the subtle worlds by lookup
  in the generator's lexicon, minus the anchors of injected defects of the same
  shape. Delivery stamps in the new format on documents without a defect are
  counted as a fourth kind and shown separately, because the generator document
  calls them texture and section 9.3 does not name them. The worlds are not
  committed, so the list is committed as
  `results/v22/merged/SUBTLE_TEXTURE_INVENTORY.json`
  (`scripts/build_v22_h5.py inventory`) under the rule D057 set for the scan
  inventory: worlds on disk are authoritative and must equal the list, the list
  is used in a clone, and the build stops if neither exists. The agent's false
  positives were still not audited by hand.
- **Tables and generated text.** New: `v22_h5_classes.tex`,
  `v22_h5_contrasts.tex`, `v22_h5_texture_fp.tex` (in `results/v22/tables/` and
  `paper/tables/`). Changed: `v22_subtle.tex` gains the
  `expense_personal_mixed` column and marks each recall column as date format,
  semantic or unchanged wording (`scripts/build_v22_tables.py`, `tex_subtle`
  only; no computation changed); the generated H5 verdict sentence gains the
  by-class reading; `results/v22/SUMMARY.md` gains a section "H5 by defect
  class"; `paper/build_v22_prose.py` writes the macros the prose uses and stops
  the build if the date-format class no longer carries most of the difference or
  if the contrast without it turns supported, so the wording cannot survive a
  rebuild that contradicts it. `scripts/rebuild_v22.sh` runs the new script.
  `tests/test_v22_analysis_scripts.py` checks that the artifact is current, that
  the class shares and the slices reconcile with the registered point estimate,
  that the semantic aggregate is the one of section 9.1, that only one row is
  called registered, and that the superseded phrases are gone.
- **Wording, everywhere H5 is described.** Paper: abstract, introduction,
  the H5 paragraph and its heading, discussion, limitations, conclusion,
  appendix. `README.md`, `paper/blog.md`, `CITATION.cff`, `.zenodo.json`,
  `llms.txt`, `docs/HANDOFF.md`, `paper/V22_HOOKS.md`. The statement now made:
  H5 is supported as registered and reported as exploratory; the whole measured
  margin is the date-format class; on the semantically reworded classes the
  agent's recall and its priced advantage do not support a claim that it reads
  wording or meaning the rules miss; that question is open. The sentences of
  D057 that describe H5 as the agent being cheaper than the frozen floors remain
  true as arithmetic and are superseded as description by this entry; D057 is
  not edited.
- **Smaller corrections in the same pass.** The paper's conclusion said the
  degradation comparison could not be re-checked on the regenerated pool because
  no agent was run on clean scans there; the text agent was (D057), only the
  pixel agent was not, and the sentence now says so. The closing sentence "on
  every comparison measured so far a deterministic pipeline carries the floor"
  could be read as true by definition; it now says that in every cell where an
  agent was measured the cheapest arm is a pipeline with no agent loop (the
  rules over OCR text or over one transcription call per page; grid in
  `results/v22/analysis.json`), except the H5 cell, and what that exception
  is. The introduction's range of decision entries is brought up to
  this entry. The repository this revision is built from has one registration
  tag, `prereg-v3`; `prereg-v1` and `prereg-v2` (and the commit the paper cites
  for `prereg-v2`) belong to an earlier development repository and are not
  present. The paper's introduction and registration appendix, `.zenodo.json`
  and `llms.txt` now say that instead of implying all three tags can be checked
  here. Frozen files and earlier entries that name those tags are left as they
  are, as are the v2-era documents under `docs/`.
- **pdfLaTeX.** D057 recorded that the standalone compile of the arXiv source
  package had been verified with tectonic only, because the installed pdfLaTeX
  lacks `lmodern`. The package built from this revision was also compiled with
  pdfLaTeX: Ubuntu's `lmodern` package was unpacked into a scratch directory
  used as `TEXMFHOME`, the tarball was extracted into an empty directory, and
  `pdflatex` was run three times with the shipped `.bbl`, no bibtex, the Latin
  Modern font map given on the command line. It exits 0 with no undefined
  reference and the same page count as the tectonic build. This was done by
  hand, outside `scripts/package_arxiv.py`, which still reports the pdfLaTeX
  path as unverified on a machine without `lmodern`; nothing was installed
  system-wide. The exact commands are in the working notes of this change, not
  in the tree.
- **Still missing.** A floor with a second date pattern was not written or run
  (it would be a change under `src/`, after the freeze), so "without the
  date-format class" is the nearest available reading of such a floor, not a
  measurement of it. No slice exists whose margin cannot come from a surface
  format; a confirmatory test of the wording question needs one, under a new
  registration, with the texture count defined beforehand. The agent arms were
  not run on the subtle slice under scan noise. Nothing was pushed or deposited.

Reversal clause: if the by-class reporting is withdrawn, delete
`scripts/build_v22_h5.py`, its line in `scripts/rebuild_v22.sh`, the three
`v22_h5_*.tex` tables, `h5_decomposition.json`, `SUBTLE_TEXTURE_INVENTORY.json`
and the H5 tests, restore `tex_subtle`, and remove the `\vttHfiveSurface…`,
`Sem…`, `NoSurf…`, `With…`, `Without…` and `Texture…` macros with the sentences
that use them; the registered artifacts are unaffected, but the registration's
sections 8, 9.1 and 9.3 are then unmet again and the paper must say so. If a
floor with a format-tolerant date rule is registered and run, or the agent's
false positives on the slice are audited by hand, H5 is rewritten from that
measurement and this entry is kept. If a rebuild finds the date-format class no
longer carries most of the registered difference, the prose generator stops and
the H5 wording is rewritten from the new artifact, not rebuilt.


## D059 — fresh-clone reproduction: bootstrap, pinned Tesseract 5, byte-identity checks; a legacy gate rerun that fails (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md` or `taxonomy.json`; no
committed episode row, shard, manifest, table or figure is changed. Every count
named here is a field of a generated artifact under `results/repro/`.

What a clone of the snapshot did before this entry, on a linux-64 machine with
`uv` and nothing else:

- `uv sync --extra dev && make validate` failed: six scan tests generate noisy
  worlds and the generator fails closed without Tesseract (D053). No document
  said the exit condition needs a system binary, and Ubuntu 22.04's package is
  4.1.1, which the pool generator refuses for registered slices.
- With no `.python-version`, uv picked the newest interpreter it knew rather
  than a stated one.
- `docs/REPRODUCTION.md` described the v1 layout: files that do not exist
  (`results/floors.json`, `results/runs/`) and a CLI spelling
  (`malha eval --arm … --world …`) that `malha eval` rejects.
- `scripts/rebuild_v22.sh` did run to completion and left the tracked tree
  unchanged, but nothing checked the second half of that sentence.

What was added, all outside the frozen files:

- **`scripts/bootstrap.sh`** (`make bootstrap`, `make doctor`): `uv sync
  --locked --extra dev`, then a report of interpreter, lock state, Tesseract
  build and `por` data, and which reproduction tiers the machine can run. It
  exits non-zero when `make validate` cannot pass. It does not skip, mark or
  relax any test.
- **`scripts/install_tesseract5.sh`** + `tools/tesseract5-linux-64.lock`: a
  user-space Tesseract 5 with `por`, every package pinned by URL and md5,
  installed under `.tools/` (gitignored). `make` exports it as
  `MALHA_TESSERACT_CMD` only when the caller has not set one.
- **`.python-version`**: 3.12, the floor of `requires-python`.
- **`scripts/repro_check.sh`** (`make repro-v22`): runs the v2.2 rebuild and
  fails unless `git status` is empty under `results/`, `paper/`, `docs/` and
  `README.md`. A rebuild that exits 0 with a drifted table is now a failure.
- **`scripts/verify_pool_repro.py`** (`make repro-pool`, `make
  repro-pool-full`): regenerates v2.2 pool worlds in a scratch directory and
  compares each `world_hash` with the committed `POOL_MANIFEST.json`. It
  refuses to write under `results/v22/pool`, refuses a Tesseract that is not
  5.x, and reports how much of each slice it covered. It calls the generator's
  `_emit_one` directly, so the `prereg-v3` tag guard of
  `generate_v22_pool.py generate` is neither used nor bypassed for a registered
  pool directory; the scratch worlds are deleted and are not evidence.
- **`scripts/fresh_clone_check.sh`** (`make fresh-clone-check`): fetches one
  commit into an empty directory and runs bootstrap, `make validate`,
  `make repro-v22` and the pool check there.
- **`.github/workflows/repro.yml`**: the same four steps on a hosted runner.
- **`tests/test_repro_tooling.py`**: the lock is fully pinned; the pool check
  refuses the committed pool directory and a missing Tesseract 5; one `clean`
  world of each slice regenerates to its committed hash inside the test suite;
  a forged hash is reported as a mismatch; the committed pool report covers
  every world of both manifests.
- `docs/REPRODUCTION.md` rewritten around four tiers; the README's Reproduce
  section now points at them.

What was measured:

- **v2.2 pools regenerate byte for byte.** `results/repro/pool_repro_report.json`:
  every world of both registered slices, all three noise regimes, regenerated
  on a machine that did not generate the originals, with the Tesseract build
  named in the committed manifests; `worlds_matching` equals
  `worlds_regenerated` equals the manifest size for both slices. The report
  names the interpreter, platform and commit. This is a statement about the
  generator and the pinned OCR binary. It says nothing about the model arms.
- **The v2.2 rebuild is byte-identical** from the committed shards, under the
  pinned interpreter and under a newer one, without Tesseract and without the
  pool worlds. `results/repro/fresh_clone_check.json` is the end-to-end run.
- **Negative: the legacy v2 oracle gate does not reproduce.** The README used
  to list `run_v2_ablation.py generate` and `gate` as reproduction steps. Run
  on this tree, `generate` emits the 501–530 worlds with the current generator
  (`gen_version` 2.2 in their `world.json`), and `gate` then fails:
  `results/repro/legacy_v2_gate_rerun.json` has `n_fail` 3 — seed 521 in each
  noise regime, where the injected `j100_vs_i155_break` is not recovered —
  while the committed `results/v2/oracle_gate.json` has `n_fail` 0. The class
  is the one D054 reports for two confirmatory seeds; whether the mechanism is
  the same was not established here. `gate` also overwrites the tracked
  `results/v2/oracle_gate.json`; the rerun was written elsewhere with
  `--gate-out` and the committed file is untouched. The defect-class list of
  every regenerated legacy world equals the one in the committed scripted rows,
  but there is no committed hash for the legacy worlds, so "the legacy pool
  regenerates" is **not** claimed. This is in line with D053's unresolved note
  on seed 501. The two commands were removed from the README's reproduction
  list and the gap is stated in `docs/REPRODUCTION.md`.

Not done, and not claimed:

- `AGENTS.md` still prints the `malha eval --arm … --world …` spelling. It is
  frozen; the working spelling is in `docs/REPRODUCTION.md`.
- The fresh-clone check ran on linux-64 only. The macOS and apt rows of the
  Tesseract table are instructions, not results.
- No model arm was rerun. The paper PDF was not compiled (no `tectonic` on the
  machine).
- The cause of the legacy gate failure, and whether the committed legacy rows
  were measured on worlds this tree can still produce, are open.

Reversal clause: if the pinned conda packages disappear upstream, replace the
lock with another Tesseract 5 build and rerun `make repro-pool-full`; if the
hashes then differ, the pool is reproducible only with the build named in the
manifests and `docs/REPRODUCTION.md` must say so. If `.python-version` is
withdrawn, rerun `make repro` under the interpreter uv then selects before
claiming tier 1–3. If the legacy gate failure is traced, add a dated entry;
`results/repro/legacy_v2_gate_rerun.json` stays. Removing this entry's scripts,
workflow, lock, tests and `results/repro/` restores the snapshot; no registered
artifact depends on them.

## D060 — release hygiene: tag audit as observed, key-shape and privacy gates, archive built from git blobs (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input (registered contrasts, designs, episode files) and no
earlier entry of this file. No episode was run or rescored and no result
number changes. Nothing was tagged, pushed to a tag, deposited or published.

- **Tag state is now an observation, not a sentence.**
  `scripts/release_gate.py tags` records which registration tags a clone
  holds, whether each tagged commit is an ancestor of the revision, whether
  the registration text at the tag is the same blob as in the revision, and,
  for a tag that is absent, whether the hashes recorded in
  `results/v22/prereg_v3_provenance.json` still match the tree. The record is
  `results/provenance/tag_audit.json`; `docs/PROVENANCE.md` renders it and
  states what each case does and does not establish. The values are in those
  two files and are not repeated here.
- **Why.** D058 and the paper describe the working repository ("one
  registration tag, `prereg-v3`"). The audit of the snapshot branch on the
  remote found a different state, recorded in the audit file. Both can be
  true of different repositories; a reader has only the clone. The earlier
  wording is left as written (D058 is not edited; the paper is not rebuilt in
  this change) and `docs/PROVENANCE.md` section 2 says which to trust for
  what. `llms.txt` now points to the audit instead of asserting a tag state.
- **Consequence for claims.** Where a tag is absent, "frozen before
  generation" is the authors' statement plus a content-hash match, not an
  inspectable timestamp. Where a tag is outside the revision's history, it
  shows the frozen text is unchanged, not when the revision's other files
  were written. This restates D048, D052 and D056; it does not weaken or
  strengthen any result, all of which were already exploratory.
- **Key-shaped-string and privacy gates.** `release_gate.py keys` and
  `release_gate.py privacy` join `make privacy-gate`; the D055 check stays.
  They report location, rule, length and a short digest, never the matched
  text. The existing gates are unchanged and none was relaxed.
- **Release archive.** `scripts/export_release_snapshot.py` previously walked
  the working directory, so an untracked file under an included directory
  (for example `docs/private/`) would have been archived, and it carried
  v2.1 paths only. It now reads the blobs of one commit, runs both gates over
  the bytes to be archived, writes a deterministic archive with a manifest of
  included and excluded files, and re-reads the archive against the manifest.
- **Not done.** No signed or public tag was created; that is the author's
  act, not a script's. The paper appendix and `.zenodo.json` still carry the
  working-repository wording, and the paper's range of decision entries ends
  at D058. Git history was not scanned for removed secrets.

Reversal clause: to withdraw, delete `scripts/release_gate.py`,
`tests/test_release_gate.py`, `docs/PROVENANCE.md` and
`results/provenance/`, restore `scripts/export_release_snapshot.py`, the
`Makefile` targets and the `llms.txt` line from the previous revision, and
keep this entry. If a tag that is absent is later pushed, or a signed tag or
immutable deposit is made, rerun the audit with `--write` and report the new
state as new; the earlier audit stays in history and the period during which
the tag was not inspectable must remain disclosed.

## D061 (wave-1 lane `artifact-release`) — deterministic public artifact packaging; nothing uploaded (2026-11-30)

Post-freeze addition outside the frozen set. It touches no file under `src/`,
not `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any `PRE-REGISTRATION*.md`,
and no file under `results/`. It adds no measurement and changes none.

- **What was added.** `scripts/build_release.py` (`build`, `verify`),
  `tests/test_release_packaging.py`, the `release` and `release-check` targets
  in the `Makefile`, and the committed index `release/v22-exploratory/`
  (`RELEASE.json`, `SHA256SUMS`, `README.md`, `BUILDINFO.json`). It replaces
  nothing: `scripts/export_release_snapshot.py` (v2.1, reads the working tree,
  non-deterministic gzip, no manifest) and `scripts/package_arxiv.py` are left
  as they are.
- **The unit is a commit.** Files are read from the git object store, not from
  the working tree, so uncommitted or ignored material cannot enter (AGENTS
  rule 10). Every tracked file is in exactly one of six bundles (`results-v22`,
  `results-v2`, `results-v1`, `paper`, `training`, `source`); `release/` itself
  is excluded because an index cannot be inside the commit it describes.
- **Determinism.** Sorted members, zeroed owner, member mtime = committer time
  of the source commit, gzip header without name or timestamp. Two builds of
  the same commit are byte-identical on one machine (tested). Across machines
  the uncompressed tar digest (`tar_sha256`) is the invariant; the `.tar.gz`
  digest also depends on the zlib build, which `BUILDINFO.json` records. This
  cross-machine statement was not measured on a second machine.
- **Privacy.** The build refuses, rather than drops, `.env` files, anything
  under `docs/private/`, weights files, the workspace-id and machine-path
  patterns of `scripts/scrub_provider_ids.py` (D055), symlinks that leave the
  tree, and credential-shaped strings. `make privacy-gate` is unchanged.
- **Numbers.** The sizes, counts and digests in `release/v22-exploratory/` are
  written by the script from the commit named in `RELEASE.json`; the README
  there is rendered from `RELEASE.json` and a test fails if the two diverge. A
  second test rebuilds the index from that commit.
- **What the committed index describes.** The commit that added the packaging
  code on top of the v2.2 exploratory snapshot, so the `source` bundle carries
  the tool that built it. The commit that adds the index and any later commit
  are not in the bundles; a release of a later commit is a new build with a new
  label.
- **Not done.** No upload to GitHub Releases, Hugging Face or Zenodo; no tag
  was created; the D022 Hugging Face collection was not touched and still
  predates v2.1. The archives are not committed (they are a rebuild away and
  `dist/` is ignored). World pools, trajectories and weights are untracked and
  therefore in no bundle; publishing them is a separate decision.
  `docs/DATASET-CARD.md` still describes a planned, unpublished artifact.

Reversal clause: delete `scripts/build_release.py`,
`tests/test_release_packaging.py`, `release/`, and the two `Makefile` targets;
nothing else depends on them. If bundles built by this script have been
published by then, keep the matching `release/<label>/` directory and this
entry so the published digests stay checkable.

## D062 — post hoc statistical robustness artifacts for the registered contrasts (2026-11-30)

- **What was added.** `scripts/build_v22_robustness.py` reads the committed
  `results/v22/episodes_v22.jsonl` and `results/v22/prereg_v3_contrasts.json`
  through the same scoring path as `scripts/build_v22_registered.py` and writes
  `results/v22/robustness/` (`robustness.json`, `ROBUSTNESS.md` rendered from
  it, and six figures): per-world paired differences, leave-one-world-out
  influence, a comparison of interval methods (registered percentile, BCa and
  stratified beside basic, studentized and normal/jackknife), a resampling
  calibration of the percentile and BCa intervals, trimming paths, and the
  dependence of each contrast on the false-positive rework price and on
  P(autuacao).
- **Status.** Post hoc and descriptive. No registered verdict, table or paper
  sentence is changed, and nothing under `src/`, the registrations, the
  contracts or the sealed result inputs is edited. The script refuses to write
  if its recomputed registered point and intervals disagree with
  `results/v22/registered_analysis.json`.
- **Separate random stream.** The extra intervals use a numpy stream, not the
  registered Python stream; the registered intervals are carried beside them
  unchanged, so the two are never mixed in one number.
- **Price curves are computed, not fitted.** The per-world difference is
  checked to be affine in the rework price at the registered price points
  before any curve is drawn; the P(autuacao) axis between the frozen profiles
  is an interpolation and the artifact reports its residual at the neutral
  profile.
- **Unflattering readings kept.** Where the percentile and BCa intervals
  disagree, where removing few worlds changes a sign or a decision, and where a
  companion contrast points the other way, the artifact says so; every number
  is in `robustness.json`, none is written here.
- **Not done.** The artifacts are not cited from the paper source, and no new
  episodes were run. The numbers are tied to the tesseract build that produced
  the committed episodes, not to the machine that rebuilds them.

Reversal clause: delete `scripts/build_v22_robustness.py`, its line in
`scripts/rebuild_v22.sh`, `tests/test_v22_robustness.py` and
`results/v22/robustness/`; the registered artifacts and the paper are
unaffected.

## D063 — the texture false-positive count is checked against its own definition; post hoc slices added, no reported number changed (2026-11-30)

The suffix names the work lane: this entry was written in parallel with others
that may also take the next number, and it is to be renumbered when they are
merged, not reworded.

- **Why.** D058 recorded that section 9.3 of `PRE-REGISTRATION-V3.md` registers
  the count of false positives on benign texture but not the rule that ties a
  false positive to a texture item, and that the rule was written after the
  rows existed. A count whose definition was chosen post hoc should be shown
  with the readings it could have had. This entry does that, on the committed
  rows only. No model was run, no world generated, and nothing under `src/`,
  no frozen file and no input artifact was changed.
- **The artifact.** `scripts/build_v22_texture_fp.py` reads
  `results/v22/episodes_v22.jsonl`, `results/v22/merged/SUBTLE_TEXTURE_INVENTORY.json`,
  `results/v22/merged/SCAN_INVENTORY.json` and `results/v22/h5_decomposition.json`
  and writes `results/v22/texture_fp_sensitivity.json`, the generated reading
  `results/v22/TEXTURE_FP_SENSITIVITY.md` and
  `results/v22/tables/v22_texture_fp_sensitivity.tex`. It first recomputes the
  D058 counts for every arm and noise level of the slice and stops unless they
  equal `h5_decomposition.json`. `scripts/rebuild_v22.sh` runs it after
  `build_v22_h5.py`. The numbers are in the generated files and are not
  repeated here.
- **The definition, checked.** The build stops unless: the rows, the texture
  inventory and the scan inventory list the same worlds; every texture scan is
  a scan of its world; no scan is listed under two texture kinds; no texture
  item is the anchor of an injected defect of the class it imitates (the D058
  exclusion, verified from the defect lists in the rows, not from the worlds);
  all arms carry the same defects for a world. They hold. A few texture items
  do anchor a defect of a different class; the count is in the artifact, and a
  slice drops every false positive that cites the anchor of an injected defect.
- **What is varied.** (a) The citation rule: D058's; scan files only; the first
  citation only; the first three; and a wider one that also accepts a citation
  of the EFD or XML record of the document a texture scan depicts. (b) The
  claimed class: the imitated class (D058 "same class"); that class or the
  class that states the same error on the other book (for example an
  ineligible-credit finding filed under the EFD class against a paraphrased
  purchase); any reworded class; any class (D058 "any class"). (c) The scorer
  mode that decides what a false positive is, over the four modes of
  `build_v22_tables.SCORER_MODES`. (d) Dropping false positives that cite a
  real defect's anchor. The sibling-class map and the wider citation rule are
  this entry's choices, made after the rows were seen.
- **Reference points.** The share of texture among the scans of the slice and
  the rate at which a scan cited by a false positive is a texture scan, with a
  seeded Monte Carlo reference that redraws each cited scan uniformly within
  its world; a placebo that scores each world's false positives against every
  other world's inventory in turn; per texture kind, false alarms per item with
  a Wilson interval beside the agent's and the floor's recall on the imitated
  class; the count by world, leave-one-world-out, and a seeded world bootstrap;
  the rework cost at the registered prices.
- **What it shows, in words.** The same-class count D058 reports is stable: it
  moves by at most one finding across every citation rule and scorer mode, it
  is zero under every placebo inventory, and it is a small share of the agent's
  false positives, concentrated in a few worlds. The any-class count is not
  informative as reported: more than half of the scans in a subtle world are
  texture, and the false positives' scan citations land on texture at the
  chance rate. The same-class count is a lower bound on "took benign texture
  for the defect it imitates": counting the sibling class and the document's
  EFD record roughly doubles it, still a minority of the false positives and
  still above every placebo. Almost all of it is one kind, the paraphrased
  purchase DANFE, the same shape on which the agent's recall is low; decoy
  receipts and benign stamps draw almost none. Most of the agent's false
  positives cite no texture item under any rule: texture is not what makes the
  agent's false positives on this slice. The rule-based arms have none under
  the same-class or sibling readings.
- **What is not claimed.** None of this is registered and none of it is used to
  read H5 or any hypothesis. It is one model, one run per world, clean scans.
  Findings rejected by the ledger gate are not in the rows. No false positive
  was read by hand: a citation is taken as what the finding is about, so a
  texture-induced finding that cites nothing near the item is missed and a
  finding that cites a texture document for another reason is counted.
  Narrations have no chance reference because the number of ledger entries per
  world is not in the committed files. The paper, `README.md` and
  `results/v22/SUMMARY.md` are not changed by this entry; the D058 sentence and
  table stand, and the any-class column should be read with the chance rate
  beside it.
- **Tests.** `tests/test_v22_texture_fp.py`: the artifact, the markdown and the
  table are current; the D058 counts are reproduced for every arm; the readings
  nest (narrower rules never count more, wider never fewer, same class within
  sibling within any class); each citation rule on hand-built findings,
  including that a ledger entry number never resolves to a document number; the
  D058 rule agrees with `build_v22_h5.cited_texture` on every committed
  finding; the definition checks stop the build on each kind of breach; the
  reference points reconcile with `h5_decomposition.json`.

Reversal clause: delete `scripts/build_v22_texture_fp.py`, its line in
`scripts/rebuild_v22.sh`, `tests/test_v22_texture_fp.py` and the three generated
files; nothing else depends on them and every reported number is unaffected. If
a new registration fixes the texture rule beforehand (D058, "still missing"),
the registered rule replaces the primary reading here and this entry is kept as
the record of why the rule was needed. If the false positives are audited by
hand, the audit supersedes the citation rules and the slices are kept as the
comparison.


## D064 — the agent's false positives get a reproducible audit frame and a bound; the hand audit itself is still not done (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md` or
`results/v22/prereg_v3_contrasts.json`, no episode row, no shard, and no
earlier entry of this file. No episode was run, rerun, dropped or rescored. No
registered point, interval, decision or status changes. Numbers are not
repeated here; each bullet names the artifact that holds them.

- **What was open.** D056, D057 and D058 each record that the false positives
  of the agent arms were not audited by hand, and D057 and D058 name such an
  audit in their reversal clauses. Nothing in the tree said which findings
  would be audited, how many, by what rule, or how much the answer could matter.
- **What is added.** `scripts/build_v22_fp_audit.py`, run from
  `scripts/rebuild_v22.sh`, reads the committed merged rows and writes
  `results/v22/fp_audit/`: the full list of false positives of the API-agent
  episodes under the primary scorer (`fp_population.jsonl`), a description of
  each by program, a seeded stratified sample as blind sheets with a key and a
  second-rater subsample (`sheets/`), statistics and the state of the audit
  (`fp_audit.json`, `REPORT.md`), and two tables (`v22_fp_audit_cells.tex`,
  `v22_fp_audit_bound.tex`). Method and verdict codes: `docs/FP_AUDIT.md`.
- **Fixed by this entry, before any verdict exists.** The population rule (the
  repo scorer, permissive mode, one finding at a time); the category rule and
  its order; the strata (cell × category); the sampling constants and the seed
  string `malha-v22-fp-audit-1`; the five verdict codes and which of them count
  as "not a false accusation"; `undecidable` counted as a false accusation.
  Changing any of these after a verdict is recorded needs a new entry.
- **The bound is post hoc.** The registered contrasts with an agent arm are
  recomputed with a share q of the agent-originated false positives unpriced.
  The q = 0 row is asserted equal to `results/v22/registered_analysis.json`.
  Every other row carries `"status": "post_hoc"` and is described as a bound:
  q = 1 would require every such finding to be upheld. The bound is reported
  because it shows which registered readings an audit could and could not
  move; it is evidence about sensitivity, not about the agent.
- **What this does not do.** No person judged any finding; `verdicts/` holds
  only a README, the artifact says `not_done`, and the tables print "not
  audited". The sheets carry model-written claim text copied from the
  committed rows; it is the claim under audit, not evidence. A model's reading
  of the sheets is not an audit (AGENTS.md rule 7) and must not be filed as
  one. The worlds are not committed, so the sheets cannot be judged from the
  clone alone; they are regenerated per `docs/V22_GENERATOR.md`.
- **Paper.** One sentence in the H1 cautions and two appendix tables. The H1,
  H5 and limitations wording is otherwise unchanged, including "not audited by
  hand".

Reversal clause: if this framing is withdrawn, delete
`scripts/build_v22_fp_audit.py`, its line in `scripts/rebuild_v22.sh`,
`results/v22/fp_audit/`, the two `v22_fp_audit_*.tex` tables in both table
directories, `docs/FP_AUDIT.md`, `tests/test_v22_fp_audit.py`, and the sentence
and two tables in `paper/malha.tex`; no registered artifact is affected. If
completed sheets are filed under `verdicts/`, the estimates appear in the
artifact on the next rebuild, and any repricing of H1 or H5 from them is a new
entry under the reversal clauses of D057 and D058, with this entry kept. If the
sampling rule must change after a verdict exists, the old sheets and verdicts
are kept beside the new ones and both are reported.

## D065 — POST HOC: the strong floor with a format-tolerant date rule is written outside `src/` and run on the H5 cell (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`, no
registered or merged result file (`results/v22/episodes_v22.jsonl`,
`registered_analysis.json`, `prereg_v3_contrasts.json`, `h5_decomposition.json`
and the rest are read, not written) and no earlier entry of this file. No agent
episode was run, rerun, dropped or rescored. The registered H5 contrast, its
interval, its decision and its exploratory status are those of D057 and D058.
Numbers are not repeated here; each bullet names the artifact that holds them.

- **What this fills.** D058 lists as still missing "a floor with a second date
  pattern", not written because it would have been a change under `src/`, and
  says the contrast without the date-format class is "the nearest available
  reading of such a floor, not a measurement of it". Its reversal clause names
  the case "a floor with a format-tolerant date rule is registered and run".
  This entry runs such a floor. It does not register it, so the clause is not
  triggered and H5 is not rewritten.
- **Where the rule lives.** `scripts/posthoc_date_floor.py`, outside `src/`.
  The counterfactual arm `ocr_rules_book4_datetol` is the findings of the frozen
  `ocr_rules_book4`, produced by the frozen code, plus `scan_cutoff_delivery`
  findings of one added rule. The added rule keeps the frozen predicate
  (delivery slip; stamp in January, day 01 to 09; year one after the document's;
  document dated December in the filed C100) and widens only how a date is
  recognised: numeric dates with slash, hyphen, dot or space, and day, Portuguese
  month name or three-letter abbreviation, year. It reads the agent-visible OCR
  cache and the filed EFD; it reads neither `truth/` nor `defects.json` and
  imports nothing from the generator's lexicon. A second arm,
  `ocr_rules_book4_datetol_anyday`, drops the day window, as a sensitivity.
- **Post hoc, and why that limits it.** The rule was written after the
  registered result, the review of D058 and the generator's stamp format were
  known. A rule written with that knowledge reads that format; that it then
  finds the defects is not evidence about how a floor frozen beforehand would
  have done. What the run measures is narrower: the size and sign of the H5 cell
  when the date parser alone is widened and nothing else moves. Every row
  carries `"status": "post_hoc"`, the arm kind `scripted_post_hoc`, and the
  artifact and its summary say so in their first line. The rows are kept in
  their own file and are never merged into `results/v22/episodes_v22.jsonl`.
- **How it was run.** The worlds are not committed. The 30 reworded worlds
  (clean scans) and the 60 original-wording worlds (clean scans) were
  regenerated with `scripts/generate_v22_pool.py generate --noise clean
  --allow-unfrozen` into a scratch directory; `--allow-unfrozen` was needed
  because the checkout has no `prereg-v3` tag, and it changes no generated byte.
  `scripts/posthoc_date_floor.py run` refuses a world whose hash differs from
  the committed `POOL_MANIFEST.json` and refuses a world on which the frozen
  floor does not reproduce the findings of its committed episode row; all 90
  worlds passed both. Rows: `results/v22/posthoc_date_floor/episodes_date_floor.jsonl`.
- **The artifact.** `scripts/posthoc_date_floor.py build` writes
  `results/v22/posthoc_date_floor/date_floor_counterfactual.json` and the
  generated `SUMMARY.md` beside it, from the post hoc rows and the committed
  agent rows, through `build_v2_tables._score_row` and
  `build_v22_tables.paired_stats`, the path of the registered contrasts. It
  holds: the registered contrast recomputed and asserted equal to
  `registered_analysis.json`; the tolerant floor against the agent on all
  classes, on the date class, without it and on the semantic classes; the frozen
  floor against the tolerant floor; the six registered price cells and
  `strict_cap3`; recall and false positives on the date class for the three
  arms; false positives on benign new-format stamps; the D058 proxy next to the
  measurement; and, on the original-wording pool, the number of worlds where the
  tolerant floor's findings equal the frozen floor's.
- **What it shows, in words.** With the wider parser the floor finds every
  date-format defect of the slice and raises no false positive of that class,
  none on a benign stamp. Against that floor the text agent is no longer
  cheaper: the interval of the contrast contains zero and the point is on the
  floor's side; the floor is cheaper in more worlds than the agent. The
  measurement coincides with the proxy of D058, as it must when both arms find
  all defects of the class and neither raises a false positive in it. On the
  three semantic classes alone the agent keeps a small advantage, already
  reported in D058; it is smaller than what the agent loses elsewhere. On the
  original wording the tolerant floor is finding-for-finding the frozen floor in
  every world, so no cell of the confirmatory pool moves. The day-window
  sensitivity changes nothing on this slice.
- **What this does not change.** H5 stays "supported as registered, reported as
  exploratory". The paper, the README, the prose macros and the tables of
  `scripts/rebuild_v22.sh` are not touched by this entry; the script is not
  added to the rebuild, since it needs worlds for `run` and its artifact is not
  an input of any registered table. Whether and how the paper cites the
  measurement is left to the integration of this branch.
- **Still missing.** The tolerant floor was not run under scan noise (the noisy
  worlds need Tesseract 5.x to regenerate byte-identically, the machine used has
  4.1.1, and no agent row exists there to compare against). No rule was written for the semantic classes. A registered test of
  the wording question still needs a slice whose margin cannot come from a
  surface format and a floor frozen before the slice is seen.
- **Tests.** `tests/test_posthoc_date_floor.py`: the parser's formats and
  non-dates; the predicate; that the script does not import the lexicon or read
  truth; on a generated world with the defect, in both wordings, one true
  positive and no duplicate; no finding on a world without the defect; the
  artifact and summary are current; the registered reading inside the artifact
  equals `registered_analysis.json`; every row is post hoc, carries the committed
  world hash and only adds findings of the date class.

Reversal clause: if this counterfactual is withdrawn, delete
`scripts/posthoc_date_floor.py`, `tests/test_posthoc_date_floor.py` and
`results/v22/posthoc_date_floor/`; nothing else depends on them and D058 reads
as before. If a format-tolerant floor is registered and run on a new slice, H5
is rewritten from that measurement under D058's clause and this entry is kept
as the post hoc precursor.

## D066 — the unmeasured v2.2 cells get a ledger and a budget-guarded resume; no cell was measured (2026-11-30)

Post-freeze tooling addition outside the frozen files. Nothing under `src/`,
`taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any `PRE-REGISTRATION*.md` or any
committed result input is changed, and no episode row, transcript or table is
added.

- **What was added.** `scripts/v22_missing_cells.py`, its tests
  (`tests/test_v22_missing_cells.py`), and two generated files:
  `results/v22/missing_cells/PLAN.json` and `docs/V22_MISSING_CELLS.md`. `plan`
  makes no model call and needs no pool world: it counts each cell that D057 and
  D058 list as still missing (and `results/v22/continuation/STATUS.json`
  `not_in_scope_and_still_unrun`) from the committed shard files and transcript
  caches. `plan --check` fails when either generated file is stale; a test
  holds the committed files to the generator's output. The counts are in the
  generated files and are not repeated here.
- **Cost and quota figures are estimates, and are labelled as such.** Tokens
  per episode come from the successful rows of a named, already measured
  reference cell; prices are `TOKEN_PRICES` in `scripts/build_v2_tables.py`. A
  family without a price in that table gets no dollar figure and must be run
  under a token cap. The provider-window figure is derived from timestamps of
  committed rows between quota errors; it is a lower bound on what one window
  allowed, so the window count is an upper estimate, and it does not cover the
  untimed transcript requests. None of these figures is a measurement of a
  missing cell, and none enters an episode file, a table or the paper.
- **Resume rules, unchanged from D054/D057.** `run` launches the existing
  runners, unmodified, in small batches. It refuses to start without an
  explicit `--max-usd` and/or `--max-tokens`, without the credential, or
  without the pool worlds, and writes nothing in those cases. It stops, without
  looping, on a provider usage-window error and on the budget. A world whose
  last row is a non-provider error is left pending and is retried only with
  `--retry-nonprovider`, which is recorded in the run journal so the retry can
  be disclosed as in D057. Every episode row is written by the runner; error
  rows are never counted as done.
- **Not done.** No credential was available where this was written, so no
  missing cell was measured and the `run` path was exercised only against a
  stub launcher in the tests and with `--dry-run`. The legacy v2 pool worlds
  are not in this tree; the cell that needs them cannot be resumed from it
  until they are restored. All listed cells are secondary or exploratory under
  the registration; the registered reading does not depend on them, and a
  later measurement of any of them is reported as a post hoc addition.

Reversal clause: delete `scripts/v22_missing_cells.py`,
`tests/test_v22_missing_cells.py`, `results/v22/missing_cells/` and
`docs/V22_MISSING_CELLS.md`; no other artifact reads them. If a listed cell is
later measured, rerun `plan`, then `scripts/rebuild_v22.sh`, and record the
measurement in a new entry; this entry is kept.

## D067 — wave-1 integration: nine lanes merged, entries renumbered, two cross-lane repairs (2026-11-30)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate BASE=<snapshot>` passes with
`--sealed`). No episode was run, rerun, dropped or rescored and no registered
point, interval, decision or status changes. Numbers are not repeated here.

- **What was merged.** The nine worker branches of the wave, each from the
  v2.2 exploratory snapshot, as merge commits on `hillclimb/w1-integrated-malha`:
  `repro`, `provenance`, `artifact-release`, `stats`, `texture-fp`, `fp-audit`,
  `date-floor`, `missing-cells`, `paper-layout`.
- **Renumbering.** Eight lanes each appended an entry numbered D059. They are
  kept whole and numbered in merge order: D059 repro, D060 provenance, D061
  artifact-release, D062 stats (was `D059-W1-STATS`), D063 texture-fp (was
  `D059-texture-fp`), D064 fp-audit, D065 date-floor, D066 missing-cells. The
  references inside each lane's own scripts, tests, docs and generated artifacts
  were changed with the heading; every generator was rerun afterwards and
  `make repro-v22` reports the tracked tree byte-identical, so the generated
  files carry the new number because their generator writes it, not by hand.
- **Repairs made by the integration.** (1) `tests/test_release_packaging.py`
  (D061) held a fixture mailbox literal that the privacy gate of D060 reports;
  the literal is now built by concatenation, as the D060 test does. The gate
  was not changed and nothing was allowlisted. (2) The D064 bound table was
  scaled below the floor that `scripts/check_paper_layout.py` enforces; it now
  passes a wrapped column specification through the layout hook, columns
  unchanged. The PDFs were rebuilt with pdfLaTeX after the merge and include
  the two D064 tables.
- **Overlap left in place.** D061 says `scripts/export_release_snapshot.py` is
  left as it was; D060 rewrote it. Both tools now exist: `build_release.py`
  (six bundles from a commit) and `export_release_snapshot.py` (one slim or
  full archive, gated). Neither was removed; choosing one is not decided here.
- **Not done.** The committed index `release/v22-exploratory/` still describes
  the packaging commit of D061, not this branch. The paper text, `.zenodo.json`
  and D058 still state the tag situation that D060 records as different in
  this repository; D062, D063 and D065 are not cited from the paper, README or
  SUMMARY. The hand audit of D064 is not done and no cell of D066 was
  measured. The branch `hillclimb/w1/malha-generator-realism` exists on the
  remote but was not among the reported checkpoints and is not merged.

Reversal clause: any lane can be withdrawn by its own reversal clause; its
number is then left unused, not reassigned. If the integration is abandoned,
the worker branches are unchanged and carry their original numbering.

## D068 — generator realism audit: five texture mechanisms behind false positives, and a v3 overlay outside `src/` (2026-11-30)

Wave-1 lane `generator-realism` (worker head f66a6347, written there as
`D059-GR`), ported in wave 2. D067 records that this branch was on the remote
but not merged; that sentence is superseded here and D067 is left as written.
Post hoc, exploratory, additive.

- **What was added.** `scripts/audit_generator_realism.py`,
  `scripts/v3_realism_overlay.py`, `results/v22/realism/GENERATOR_REALISM.{json,md}`
  (generated), `docs/V3_GENERATOR_REALISM.md`, `tests/test_generator_realism.py`.
- **What was not touched.** Nothing under `src/`, no taxonomy, contract,
  registration, episode row, design, registered analysis, table or paper
  source. The overlay patches `forge.generator.simulate` on the imported module
  inside a context manager, in the audit process only, and restores it; a test
  checks that 2.2 output is identical before and after.
- **What it reads.** D058 left the agent's false positives unaudited. This is
  a programmatic audit, not the hand audit D058 asks for: it attributes false
  positives to generator mechanisms by citation and by quoted evidence. The
  attribution rule and the five mechanisms were chosen after reading the
  episode rows, so every count is descriptive. "Consistent with texture" is
  not "caused by texture"; the report prints base rates for that reason.
- **Negative and unflattering parts kept.** The rules floors' own false
  positives on the pool are the collateral numbering gap of `unrecorded_nfe`
  (T5), a generator/label defect and not noise. One class misses oracle
  agreement at one seed of the audit's gate under unmodified 2.2; it is
  reported as found and not investigated here. The overlay leaves weekend
  dating, the day-28 ceiling and the value distribution as they are.
- **Not claimed.** No agent ran on overlay worlds; no loss, contrast or verdict
  was recomputed with texture-consistent false positives removed, and none
  should be under the current registration.

- **Integration (wave 2).** The two worker commits were cherry-picked onto
  the D067 state; the only conflict was this file. The entry is renumbered
  from `D059-GR` to D068 by the D067 rule, in the script, test, doc and, by
  rerunning the script, the generated artifact. Before the renumbering,
  `audit_generator_realism.py --check` on the integrated tree reported the
  worker's artifact current, byte for byte; after it, the only difference in
  the regenerated JSON and report is the decision reference
  (`tests/test_generator_realism.py` holds the artifact to its input hashes).
  Added: `make realism-audit` and `make realism-check` (minutes, 8 cores; not
  part of `make validate`, whose tests check the committed artifact without
  rebuilding it), and a cross-lane test that this audit and the D064
  population, built by different code, count the same false positives per
  agent cell and claimed class. The D064 cell `agent_v2_ledger+deepseek` is
  not in `episodes_v22.jsonl` and so has no row here.

Reversal clause: delete the five paths above, the two Makefile targets and
this entry; nothing else
depends on them. If a v3 generator is registered, the corrections move into
`src/malha/forge` under that registration's decision, the overlay is deleted,
and the attribution rule is fixed in the registration before any agent run.

## D069 (wave-2 lane `seed521`) — the legacy v2 gate failure on seed 521 is traced: generator drift moved the break onto a row the oracle does not read (2026-11-30)

Post-freeze entry, diagnosis only. No frozen file is edited: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. The oracle, the engine and the generator are not
patched, the gate is not relaxed, and both gate files stay as committed:
`results/v2/oracle_gate.json` (passing, legacy) and
`results/repro/legacy_v2_gate_rerun.json` (failing, D059). No episode was run
or rescored and no reported number changes. Every figure below is a field of
`results/repro/legacy_v2_seed521_diagnosis.json`, written by
`scripts/diagnose_legacy_seed521.py build`; the artifact is cited instead of
the value wherever a value could go stale.

D059 left open why `run_v2_ablation.py generate` + `gate` fails on seed 521
with the current tree. The cause has two parts, and both are needed.

- **Part 1: the current generator does not rebuild the legacy world.** All
  defect injectors of a world share one stream, `Random(seed ^ 0xDEFE)`. In
  the gen 2.0 and 2.1 trees `_inj_scan_cutoff_delivery` took the latest
  December sale without a draw; in gen 2.2 it draws one of the planned
  canhotos from that stream. On seed 521 the class list is the same but the
  stream is one draw longer (`focus.by_tree.*.injection_rng_draws`,
  `first_rng_divergence_from_worktree`), so the last draw, the J100 row of
  `_post_j100_break`, lands elsewhere: the committed legacy rows carry the
  break on `focus.committed_legacy_rows.j100_cod_agl`, the current tree puts
  it on `focus.by_tree.worktree.j100_defects[0].cod_agl`. The candidate rows
  are the same in every tree (`n_nonzero_j100_rows`).
- **Part 2: the row it lands on is one the oracle does not read.**
  `INV-J100-I155` compares a J100 row only when its code is an analytic I050
  account. The new row is an aggregate (`row_is_analytic_account: false`), the
  engine emits no `INV-J100-I155` finding (`engine_inv_j100_i155_keys`), and
  the defect is counted as not recovered. The break is in the rendered file:
  the aggregate differs from the December I155 closings below it by exactly
  the injected amount (`aggregate_rollup_mismatches`, a diagnostic
  recomputation made by the script, not an oracle verdict). This is the blind
  spot D054 recorded for seeds 635 and 647; those two worlds were not
  re-examined here.
- **Causal check.** With nothing changed under `src/`, the script answers that
  one extra draw from a side stream so the shared stream is consumed as the
  legacy trees consume it. The current tree then picks the legacy row and the
  gate recovers it (`focus.counterfactual_without_the_extra_draw`). That world
  is a counterfactual and was never measured.
- **The legacy gate itself reproduces from legacy source.** `src/` of
  `prereg-v2`, of `v2.1-corrected-artifacts` and of the gen 2.1 snapshot
  commit named in `source_trees` was exported with `git archive` and run
  unmodified on seeds 501–530, `clean`. In each of them the defect list of
  every seed equals the one in `results/v2/episodes_scripted.jsonl`
  (`legacy_pool_501_530.<tree>.seeds_whose_defects_equal_committed_legacy_rows`)
  and no seed fails the gate (`gate_failing_seeds`). The engine tree is
  identical in all four source trees (`source_trees.*.engine_tree`): the
  failure is not an oracle or engine regression.
- **Answer to D059's second open question.** The current tree does not produce
  the worlds the committed legacy rows were measured on. Under gen 2.2 the
  defect list differs from the committed rows on the seeds listed in
  `legacy_pool_501_530.worktree.seeds_whose_defects_differ_from_committed_legacy_rows`;
  the class multiset is unchanged on every seed, which is why D059's
  class-list comparison did not see it. Seed 521 is the only one where the
  moved defect also falls outside what the oracle reads.
- **The legacy pass was not a property of the generator.** The injector has
  always drawn among all non-zero J100 rows, aggregates included
  (`nonzero_j100_rows_not_analytic_over_nonzero_j100_rows`). The legacy pool's
  J100 breaks (`seeds_with_j100_defect`) all landed on analytic rows. The
  committed `n_fail: 0` is true of those worlds; it is not evidence that the
  class is always recoverable.

Decisions:

- The legacy v2 pool is reproducible **from the legacy tags only**, and only
  as far as the defect lists and the `clean` book-side gate were compared
  here. `run_v2_ablation.py generate` on the current tree yields gen 2.2
  worlds on seeds 501–530; they are not the legacy pool and must not be
  reported under its name. `docs/REPRODUCTION.md` says so.
- The oracle is not amended and the failing rerun is kept. D056 already
  requires the aggregate-row check to be fixed, in a dated entry, before any
  world of a new registration is generated. Added here for that entry: give
  each injector its own stream derived from the seed and the class, so that a
  change to one injector cannot move another class's defect.

Not done, and not claimed:

- Byte identity of the legacy worlds. No committed hash exists for them; only
  defect lists and gate results were compared, on `clean` worlds. The
  `mild_scan` and `noisy_scan` rows of the failing rerun were not regenerated
  (no Tesseract on the machine); the gate reads only the book files and the
  perfect OCR cache, so the three failures are read as one world under three
  labels, which is an inference from the gate's inputs, not a rerun.
- D053's note on a scripted row of seed 501 is not addressed.
- Whether any legacy *score* would change on the gen 2.2 worlds. No arm was
  run on them.

Tests: `tests/test_legacy_seed521_diagnosis.py` pins the failure as it is
(the gate misses exactly the J100 break; the row is not analytic; the break is
in the file), the one-draw divergence, the counterfactual, the agreement of
the artifact with a fresh probe, and — when the `prereg-v2` tag is present —
the gen 2.0 tree regenerating the committed defects.

Reversal clause: if a later probe finds a seed where a legacy tree does not
reproduce the committed defect list, or a clone where the artifact does not
rebuild (`build --check`), the "reproduces from legacy source" statement is
withdrawn for that tree and this entry is amended by a dated entry. If the
snapshot commit is not present in a clone, `build` records it under
`skipped_refs` and `--check` reports drift there; the tags suffice for the
tests. Removing the script, the test and the artifact restores the previous
state; no registered artifact depends on them.

## D070 — POST HOC: the missing-cells cost estimator is backtested on measured cells and the dry run reports what a cap admits; no cell was measured (2026-11-30)

Post-freeze tooling addition outside the frozen files, continuing D066. Nothing
under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, any
`PRE-REGISTRATION*.md` or any committed result input is changed. No episode
row, transcript or table is added, and no registered point, interval, decision
or status changes.

- **No cell was measured.** The lane was to run the cheap provider-backed
  cells only if a credential already existed in the environment. None did
  (`OPENCODE_API_KEY` unset, no `.env`), so nothing was run and no row was
  written. The ledger counts of D066 are unchanged.
- **Backtest added.** `scripts/v22_missing_cells_backtest.py` replays each
  reference pattern the plan uses (same arm on another pool, another variant
  of the same model, the first rows of the cell itself, the first share of a
  transcript cell) on cells that are measured and committed, and compares the
  plan's prediction with the measured total. It also replays the budget
  guard's per-batch charge. Outputs, both generated:
  `results/v22/missing_cells/ESTIMATE_BACKTEST.json` and
  `docs/V22_MISSING_CELLS_BACKTEST.md`; `--check` and a test hold them to the
  generator. The figures are in the generated files and are not repeated here.
- **What it found, in words.** The mean estimate missed the measured total in
  both directions, most for the cross-variant pattern. The guard's per-unit
  worst case, taken from a short prefix of a cell, was exceeded by later units
  of the same cell, and some replayed batches cost more than the guard had
  charged. The earlier statement in the `Budget` docstring that a cap is
  passed by at most rounding was therefore wrong and is corrected. The guard
  logic itself is unchanged: it still stops before the next batch on measured
  spend.
- **Dry run.** `run --dry-run` now also prints, per command, how many units
  the caps would admit at the reference maximum, charged across cells in run
  order and stopping at the first batch that does not fit. It still launches
  nothing and writes nothing; exit codes are as before. `plan` gained two
  sentences in the generated ledger pointing at the above.
- **Limits.** The backtests are analogues: none has the model, noise and pool
  of the open cell it stands for; the cross-pool pattern has a single pair, at
  clean noise; the deepseek cells are judged by glm-flash analogues; the
  legacy-pool cell has no analogue and is not backtested. A ratio range over a
  few backtests is a description, not an interval. Restated estimates remain
  estimates and enter no episode file, table or the paper.

Reversal clause: delete `scripts/v22_missing_cells_backtest.py`,
`tests/test_v22_missing_cells_backtest.py`,
`results/v22/missing_cells/ESTIMATE_BACKTEST.json` and
`docs/V22_MISSING_CELLS_BACKTEST.md`, and revert `scripts/v22_missing_cells.py`
and `tests/test_v22_missing_cells.py` to their D066 state, then rerun `plan`;
no other artifact reads them. D066 is kept.

## D071 — POST HOC: the false-positive hand audit gets evidence sheets, a reviewer guide and a sheet checker; still no human verdict (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. `scripts/build_v22_fp_audit.py`, the D064 sample, sheets, key, report
and tables are byte-identical to before. No episode was run or rescored and
no reported number changes. Numbers are not repeated here; each bullet names
the artifact that holds them.

- **What was open.** D064 issued blind sheets that give, per sampled false
  positive, the class, the citation strings and the agent's text. To judge a
  row a person had to regenerate the world, find each cited record by hand and
  find the ledger lines behind a cited document. Nothing checked a returned
  sheet beyond the code being in the codebook, and nothing recorded whether a
  person had judged it.
- **What is added, for the reviewer.** `scripts/build_v22_fp_evidence.py`
  regenerates the worlds of the sample into a scratch directory, stops unless
  every `world_hash` equals the committed `POOL_MANIFEST.json`, and writes
  `results/v22/fp_audit/evidence/`: one Markdown sheet per sampled item, an
  index, `evidence.jsonl` and `EVIDENCE_MANIFEST.json`. A sheet holds the
  cited records with their file line numbers and parent/child lines, the
  participant and account lines they refer to, the records linked by document
  number (ledger postings, ECD lançamentos, EFD documents, NF-e XML fields,
  scan and OCR text), the two class descriptions, the regeneration command and
  a table of where each checkable token of the claim occurs. `--packet` writes
  a local HTML copy with the scan images; it is not committed.
  `docs/FP_AUDIT_REVIEWER.md` is the reviewer guide: who may judge, what may
  be opened, the decision order for the five codes, and how to finish.
- **What is added, for intake.** `scripts/check_v22_fp_verdicts.py` checks
  every sheet under `verdicts/`: rows and issued columns equal the issued
  sheet, code, date, auditor and `evidence_checked` are present and well
  formed, the auditor id does not name a model or program, and a judged sheet
  has an attestation file stating that a person judged it, whether the key or
  truth was opened first, and any model assistance. It warns (W01–W09, listed
  in the guide) where a verdict and the program's record lookup point in
  different directions or a required note is missing, and writes a two-rater
  disagreement worksheet with blank resolution columns. Both scripts run from
  `scripts/rebuild_v22.sh` (the evidence in its offline `--check` mode).
  `tests/test_v22_fp_evidence.py` covers both.
- **Blinding.** The evidence builder reads the blind primary sheet, the
  committed pool designs and manifests, `taxonomy.json`, and six kinds of
  world file through an allow-list (the files the agent had). It does not
  read `sheets/key.csv`, `fp_population.jsonl`, or a world's `defects.json`,
  `truth/` or `world.json`; a test observes the files opened while a record
  is built. The sheets therefore carry no arm, model, mechanical category or
  injected-defect information.
- **What this is not.** No verdict was entered: `verdicts/` still holds only
  its README, `REPORT.md` still says the audit is not done, and the D064 bound
  is unchanged. The token table and the citation status are string lookups by
  a program; they are counted in `EVIDENCE_MANIFEST.json` over all sampled
  items together, are not broken down by arm, and are not an estimate of how
  many claims are true. A citation marked not found is not evidence that the
  claim is false (a claim about a missing lançamento number cites a record
  that is rightly absent; the sheet then shows the neighbouring numbers). The
  checker's warnings never set or change a verdict, and an auditor id or an
  attestation is a statement by the person filing it, not something a program
  can verify.
- **Limits.** The evidence depends on the OCR engine: the noisy worlds need
  Tesseract 5.x and the manifest records the version used; the world hash
  check is what ties a sheet to the committed pool. OCR words are regrouped
  into lines by their boxes for reading, which can misplace a word; the image
  is the evidence. Linked records are found by document number only, capped
  per item as the manifest states. The reviewer guide's decision order is new
  wording for the D064 codebook, written after the results were known and
  before any verdict exists; it does not change the codes or which codes count
  as defensible.

Reversal clause: delete `results/v22/fp_audit/evidence/`, the two scripts,
the guide, the test and the two lines in `scripts/rebuild_v22.sh`; D064 is
then as it was. If a completed sheet shows the decision order or a warning
steered verdicts, the affected rule is withdrawn by a dated entry and the
sheet is reported with the rule it was judged under.

## D072 — POST HOC: the checks of D062–D065 are carried into the paper, README and SUMMARY by one generator (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run, rerun, dropped or rescored. No
registered point, interval, decision or status changes. Numbers are not
repeated here; they are in the generated files named below.

- **What was missing.** D067 records that D062, D063 and D065 were cited from
  neither the paper, the README nor `results/v22/SUMMARY.md`, and the paper's
  decision range ended at D058. Two sentences had also become false: the paper
  and the README said no floor with a second date pattern was run, and D065 ran
  one.
- **What is added.** `scripts/build_v22_posthoc_digest.py` reads the four
  committed artifacts (date-tolerant floor, texture sensitivity, robustness,
  false-positive audit frame) and writes `results/v22/posthoc_digest.json` with
  their SHA-256, two tables and a macro file under `results/v22/tables/` and
  `paper/tables/`, a paper-side copy of the D063 table, the last section of
  `results/v22/SUMMARY.md`, and the README block between the `v22-posthoc`
  markers. It computes nothing: each figure is copied from one artifact.
  `scripts/rebuild_v22.sh` now also re-runs `scripts/posthoc_date_floor.py
  build` (analysis of committed rows; no world is read) and then this script.
- **How the wording is held to the numbers.** The sentences around the figures
  are hand-written. The generator lists each directional statement they make
  (`prose_guards` in the digest) and stops if one no longer holds; tests check
  that the committed digest, tables, SUMMARY section and README block equal a
  fresh build and that the paper uses no macro the generator lacks.
- **What the text now says, in words.** Registered H5 stands as registered.
  Against the post hoc date-tolerant floor the contrast is not resolved, with
  the point on the floor's side, and no registered price cell favours the
  agent; the paper says this in the introduction, the H5 section, the
  limitations and the conclusion, and says each time that the measurement is
  post hoc. The same-class texture count is reported as a lower bound and the
  any-class count as uninformative alone. H1 is reported as depending on the
  interval method and stays not resolved under the registered rule; H3 as
  having no stable sign. The hand audit is reported as not done, with the count
  of verdicts.
- **Not done.** The tag wording that D060 contradicts (paper appendix,
  `.zenodo.json`, D058) is not touched. No cell of D066 was measured and no
  audit sheet of D064 was judged.

Reversal clause: delete the script, its outputs, the README block, the SUMMARY
section and the paragraphs and tables that use `\vph` macros; the sentence
about the second date pattern must then still say that D065 ran one. Withdrawing
any of D062–D065 by its own clause requires removing its part here.

## D073 (wave-2 lane `provenance-consistency`) — the paper and the deposit metadata state the tag situation the audit observed; one sentence of D058 is superseded (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. Nothing was tagged, pushed to a tag,
deposited or published.

- **The contradiction.** D058, the paper's registration appendix and the
  `.zenodo.json` notes said that the repository carries one registration tag,
  `prereg-v3`, and that `prereg-v1` and `prereg-v2` are not present. The tag
  audit of D060 (`results/provenance/tag_audit.json`) observed the reverse in
  the clone and on the remote. D060 and D067 recorded the disagreement and left
  it open. The audit was rerun at the wave-1 integrated revision with the
  remote queried and gives the same statuses; the values are in the audit file
  and in `docs/PROVENANCE.md`, not here.
- **Which side is corrected.** The audit is a program's observation of what a
  reader of the clone has; the three sentences were the authors' account of a
  working repository the reader does not have. The sentences are corrected to
  the observation. The authors' account of when each registration was written
  is kept and labelled as their statement.
- **What supersedes what.** The sentence of D058 beginning "The repository
  this revision is built from has one registration tag" no longer describes
  this repository and is superseded by `results/provenance/tag_audit.json`.
  D058 is not edited. Everything else in D058 stands.
- **How it is kept consistent.** `scripts/provenance_consistency.py build`
  writes, from the audit alone, `results/provenance/tag_statement.json`,
  `paper/tables/provenance_macros.tex` and `paper/tables/provenance_tags.tex`.
  The paper's tag paragraph, its tag table, the tagged commits it names and
  the upper end of its range of decision entries are those macros; the
  `.zenodo.json` notes carry the generated statement verbatim. `check`, now
  part of `make provenance-gate` and therefore of `make validate`, fails when a
  generated file is stale, when the notes or the paper do not carry the
  generated text, when the decision range is typed by hand, or when the paper,
  `.zenodo.json`, `CITATION.cff`, `llms.txt`, `README.md`,
  `docs/PROVENANCE.md`, `paper/blog.md` or the release README asserts a tag
  state the audit contradicts. The forbidden sentences are derived from the
  audit, so a sentence is refused only while the observation against it
  stands. `tests/test_provenance_consistency.py` covers both directions.
- **A test that required the contradicted sentence.**
  `tests/test_v22_analysis_scripts.py` asserted that the paper contains "are
  not present in this one". That assertion is replaced by its negation and by
  a requirement that the paper use the generated tag text. No other assertion
  of that test is changed and none is removed.
- **Also changed.** `README.md` named `prereg-v3` as a tag; it now names it as
  a registration and points to `docs/PROVENANCE.md`. Section 2 of that file no
  longer tells the reader that the paper and the metadata differ from the
  table. The PDFs were rebuilt.
- **Limits.** The check matches sentence shapes; a differently worded false
  claim passes. The audit observes one clone and one remote at one revision
  and says nothing about the authors' development repository. No claim about
  timing is strengthened: where the tag is absent the freeze is checkable by
  content hash only, and where it is outside the history it shows the text is
  unchanged and nothing else. v2-era documents under `docs/`, dated reports
  and earlier entries that name tags are left as written. The audited revision
  printed in the paper is the parent of the commit that carries the audit.

Reversal clause: to withdraw, delete `scripts/provenance_consistency.py`, its
test, the three generated files and the `Makefile` line, restore the paper
paragraphs, `.zenodo.json`, `README.md` and `docs/PROVENANCE.md` from the
previous revision, and keep this entry. If a tag's state changes (pushed,
signed, deleted), rerun `release_gate.py tags --remote origin --write` and
`provenance_consistency.py build`, rebuild the PDFs, and report the new state
as new.

## D074 (wave-2 lane `release-index`) — one packaging engine; the committed release index is rebuilt from the integrated head; nothing uploaded (2026-11-30)

Post-freeze change outside the frozen set. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json`, no sealed result input and no file under `results/`. No
episode was run or rescored and no result number changes. Nothing was tagged,
uploaded, deposited or published. This entry settles the overlap that D067
left open and replaces the index that D067 lists as stale.

- **The overlap, resolved.** D060 and D061 each wrote a tool that archives a
  commit from the git object store: `export_release_snapshot.py` (one slim or
  full archive, the D060 scanners, an allowlist, a tag observation) and
  `build_release.py` (six bundles, its own checks, an index). They read the
  tree twice, wrote tar and gzip twice, disagreed on symlinks (the exporter
  dropped them without a record) and each ran only its own gate. Now
  `scripts/build_release.py` is the only engine and
  `scripts/export_release_snapshot.py` is a command-line front end to it. Its
  flags, output names and the `make export-check` target are unchanged.
- **Gates are a union, not a choice.** Every archive now passes both the D061
  packaging checks and the D060 key-shape and privacy scanners over the bytes
  to be archived. Nothing was relaxed and nothing was allowlisted. The
  allowlist, when one exists, is read from the commit being packaged; before,
  the exporter read it from the working directory, so an uncommitted
  allowlist could have accepted a finding.
- **Layout.** A build writes the six bundles (unchanged partition), one `slim`
  snapshot archive with its manifest under `snapshot/`, `FILES.sha256`,
  `RELEASE.json` (schema `malha-release/2`), `SHA256SUMS`, `README.md` and
  `BUILDINFO.json`. `verify` additionally checks that the snapshot is exactly
  the bundles minus the files its manifest lists as excluded. The slim rules
  gained two: committed release indexes, and a symlink whose target another
  rule excludes (one such link exists in the tree; it was silently absent from
  the D060 archive and is now a listed exclusion).
- **What is and is not a function of the commit.** The tag observation of
  D060 describes the clone, not the commit. In the layout it is written to
  `BUILDINFO.json`, which was already the one file outside the deterministic
  output, and the snapshot manifest in the layout does not carry it; a test
  builds the same commit with and without a tag and compares every other
  byte. The standalone exporter still writes the observation into its
  manifest, as D060 specified, so that archive is byte-stable per clone only;
  its docstring now says so.
- **The committed index.** `release/v22-exploratory/` described the packaging
  commit of D061. It is replaced, under the same label, by an index of the
  commit that carries this entry and the code above; the commit that adds the
  index is its child, since an index cannot be inside what it describes. The
  earlier index was never published and stays in git history. It could not
  have been kept beside the new one: the D061 commit holds the test fixture
  mailbox that D067 repaired, so under the union of gates that commit is
  refused, which is the gate doing its work, not a regression. Sizes, counts
  and digests are in `release/v22-exploratory/RELEASE.json` and are not
  repeated here.
- **Determinism, as measured.** Two builds of one commit are byte-identical
  (tested). On this one machine the same commit was also built with three
  CPython versions, one of them linked to a different zlib, and `RELEASE.json`
  was identical in all three, compressed digests included. That is a one-time
  observation, not a gate, and not a second machine: across machines the
  uncompressed `tar_sha256` remains the stated invariant, as in D061.
- **Not done.** No upload, tag, DOI or deposit. The index describes this
  branch's parent-of-index commit and goes stale at the next commit, as any
  committed index must; `make release-index RELEASE_LABEL=<label>` rebuilds
  it. The gates still match shapes only and still do not scan git history
  (D055, D060). `docs/W1_INTEGRATION_REPORT.md` is a dated report and is left
  as written. The `full` profile of the standalone exporter still includes
  `release/`.

Reversal clause: restore `scripts/build_release.py`,
`scripts/export_release_snapshot.py`, `tests/test_release_packaging.py`,
`release/`, the `Makefile` targets and section 4 of `docs/PROVENANCE.md` from
the parent of this change and keep this entry. If archives of this layout are
published, keep the matching `release/<label>/` directory so the published
digests stay checkable, and publish a later commit as a new build under a new
label rather than by editing this one.

## D075 — arXiv source package: independent verifier and recorded hashes (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. The paper source, its tables, figures and PDFs are not
changed. No episode was run and no number is added, changed or repeated here.
Nothing was submitted to arXiv or to any other venue.

- **What was added.** `scripts/verify_arxiv_package.py` checks the output of
  `scripts/package_arxiv.py` with its own code instead of the packager's. It
  builds the package twice and requires identical bytes; requires every member
  other than the built `malha.bbl` to equal the file tracked under `paper/` at
  HEAD; extracts the package into an empty directory without `refs.bib` and
  compiles it with pdfLaTeX from the shipped `.bbl`; requires the files
  pdfLaTeX read from that directory (its `-recorder` list) to be exactly the
  files shipped; rejects a log with an error, an undefined or multiply-defined
  reference or citation, a rerun request, a missing file or an overfull box,
  and a PDF whose text has a PENDING box or `??`; requires bibtex on the
  shipped `refs.bib` to reproduce the shipped `.bbl`; compiles with tectonic
  when it is installed and requires the same page count; and requires the text
  and page count of the committed `paper/malha.pdf` to equal the standalone
  build. `make arxiv-package` writes the result to `paper/arxiv/MANIFEST.json`
  (tarball hash and size, per-file hashes, page counts, engine versions);
  `make arxiv-check` repeats the verification and fails if the package differs
  from that manifest.
- **What is gated.** `tests/test_arxiv_package.py` runs under `make validate`
  without TeX: it fails when a paper source listed in the manifest no longer
  has the recorded hash, so a change to the paper needs `make arxiv-package`
  rerun, and it checks that the verifier rejects unsafe or stamped tar members
  and each kind of bad log line. The compile itself is not part of
  `make validate`, which stays runnable without a TeX installation.
- **Result on this revision.** The verification passed with pdfLaTeX and
  tectonic on the machine where this was written; the values are in the
  manifest and are not copied here. The pdfLaTeX path that D057 and D058
  recorded as unverified by the script, or verified by hand, is now verified
  by the script, with `lmodern` installed from the distribution package.
- **Not done, and limits.** The tarball is not committed, only its hashes. Its
  bytes depend on `malha.bbl`, which bibtex writes from `refs.bib` with the
  installed `plainnat.bst`; a TeX installation with a different `natbib` may
  write a different `.bbl` and so a different tarball hash, in which case
  `make arxiv-check` fails on the tarball hash while the per-file hashes of the
  tracked sources still match. The engines here are older than the TeX Live
  that arXiv currently runs; a compile on arXiv's own system was not done and
  cannot be without a submission. `malha.tex` has no `\pdfoutput=1` line; the
  compiler is chosen at submission. arXiv metadata (title, abstract text,
  categories, licence) is not prepared or checked by this entry.

Reversal clause: delete `scripts/verify_arxiv_package.py`,
`tests/test_arxiv_package.py`, `paper/arxiv/` and the two Makefile targets and
the row in `docs/REPRODUCTION.md`; `scripts/package_arxiv.py` is unchanged and
no other artifact reads them.

## D076 — the v2.2 Hugging Face folder is built, indexed and planned; nothing was uploaded (2026-11-30)

- **What exists.** `scripts/build_hf_artifacts.py` builds, from a commit and
  not from the working tree, the folder meant for the dataset repository
  `caiotheodoro/malha-benchmark`: a generated card, `VERSIONS.json`,
  `MANIFEST.json`, `SHA256SUMS`, and `v2.2/` holding the loose v2.2 result
  files plus the six deterministic bundles of D061 (`build_release.py` is
  reused, not copied). `make hf-artifacts`, `make hf-check`, `make hf-plan`.
  The committed index is `release/hf-v2.2/`; every count, size and digest is
  in that index and is written by the builder, none by hand.
- **Status carried by the card.** v2.2 is exploratory: the card quotes the
  guard section of `results/v22/SUMMARY.md` from the same commit, including
  the failed oracle guard. The privacy and key-shape gates of D060 run over
  every loose file; a finding stops the build.
- **v2.1 is kept and marked stale.** Everything goes under `v2.2/`; the only
  remote path overwritten is the root `README.md`. No remote path is deleted.
  The plan first tags the present remote head `v2.1`, then uploads, then tags
  `v2.2-exploratory`, then downloads and checks the round trip.
  `VERSIONS.json` names v2.1 as stale and where it remains readable.
- **Not uploaded.** No Hugging Face credential was present on the machine, so
  the run was a dry run. `release/hf-v2.2/UPLOAD_PLAN.md` holds the exact
  commands and `REMOTE_STATE.json` the remote listing read from the public
  API without a token. `malha-traces` and the 8B adapter repository stay
  v2.1 and are not touched; the collection page is not edited.
- **Limits.** The shard directories and the symlinked paths are only in the
  bundles, not as loose files; the manifest lists them. The index describes
  the commit it names, which is the parent of the commit that adds the index;
  a later commit needs `make hf-artifacts` again. The upload path with
  `--execute` has never been run against the real repository.
- **Frozen inputs.** `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`,
  the pre-registrations and `results/` are unchanged.

Reversal clause: delete `scripts/build_hf_artifacts.py`,
`tests/test_hf_artifacts.py`, `release/hf-v2.2/` and the three Makefile
targets; nothing else depends on them and no remote state was changed.

## D077 — wave-2 integration: nine lanes merged whole, one ported in part, entries renumbered (2026-11-30)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate BASE=<wave-1 head>` and
`BASE=<snapshot>` pass with sealed inputs). No episode was run, rerun, dropped
or rescored and no registered point, interval, decision or status changes.
Numbers are not repeated here. Nothing was tagged, uploaded, deposited,
submitted or opened as a pull request.

- **What was merged.** As merge commits on `hillclimb/w2-integrated-malha`,
  each from the wave-1 head: `generator-integration`, `seed521`,
  `missing-cells-measure`, `fp-adjudication`, `h5-prose-integration`,
  `provenance-consistency`, `release-index`, `arxiv-package`,
  `hf-v22-artifacts`.
- **Renumbering.** All ten lanes appended an entry numbered D068; none edited
  an earlier entry (each lane's file begins with the wave-1 file, byte for
  byte). They are kept whole and numbered in merge order by the D067 rule:
  D068 generator-integration (unchanged), D069 seed521, D070
  missing-cells-measure, D071 fp-adjudication, D072 h5-prose-integration, D073
  provenance-consistency, D074 release-index, D075 arxiv-package, D076
  hf-v22-artifacts. The references in each lane's own scripts, tests and docs
  were changed with the heading and the generators rerun, so generated files
  carry the number their generator writes.
- **Ported in part: `adversarial-readiness` (worker head f92c5993).** That lane
  and `h5-prose-integration` both carried the D065 measurement into the paper,
  each with its own macros, paragraph, table and SUMMARY section. Merging both
  would print the same measurement twice from two generators. The D072 digest
  is kept as the one mechanism because it also carries D062, D063 and D064.
  From `adversarial-readiness` the integration took what D072 lacked: the
  corrected sentences in `docs/HANDOFF.md`, `llms.txt`, `paper/blog.md` and the
  README lead; the clause in the paper's contribution list and in the
  discussion (written with the D072 macros); and its regression test, reduced
  to the stale-denial, artifact and front-matter checks
  (`tests/test_h5_date_floor_disclosure.py`). Not taken: its changes to
  `paper/build_v22_prose.py` and `scripts/build_v22_paper.py`, its table
  `v22_h5_date_floor`, its `\vttHfiveDateTol*` macros, its PDFs and its
  decision entry, whose text describes those files. The finding it recorded is
  this: after D067 the paper, README, HANDOFF, `llms.txt` and blog denied a
  measurement the repository held, and that measurement is unfavourable to the
  only cell where an agent is ahead of the strong floor.
- **Conflicts.** `Makefile` (four lanes; targets combined, `validate` keeps
  every gate). `paper/malha.tex` and `paper/V22_HOOKS.md` (D072 and D073; both
  sides kept, the decision range is the generated macro of D073).
  `scripts/rebuild_v22.sh` merged without conflict and runs the steps of D071
  and D072.
- **Regenerated at the integrated head.** The tag audit and its generated
  statement (D073), the PDFs, the arXiv manifest (D075), the release index
  (D074) and the Hugging Face index (D076). The last three name the commit they
  were built from, which is the parent of the commit that stores them.
- **A pre-existing test assertion was changed by D073** and is kept changed:
  it required a sentence the tag audit contradicts. **D072 changed one
  assertion** of `tests/test_v22_analysis_scripts.py` from whole-file equality
  of `SUMMARY.md` to equality of the part before the digest section; the digest
  section has its own test.
- **Wiring between lanes, found by the full test run on the merged tree.**
  (a) `scripts/build_hf_artifacts.py` (D076) read the built-in gate counts
  under the key of the release manifest it was written against; D074 moved
  them to `gates.builtin`. The builder now reads the new key; the counts are
  the same quantities. (b) `tests/test_hf_artifacts.py` compared the rebuilt
  `MANIFEST.json` byte for byte; D074 added `BUILDINFO.json`, which records the
  building clone's checked-out revision, so its hash differs on any later
  checkout. The test now compares the manifest in full except that one entry's
  size and hash, and still requires the entry to be listed. (c)
  `tests/test_v22_posthoc_digest.py` (D072) required the typed range
  `D001--D<last>` in the paper; D073 forbids a typed range. The test now
  requires the D073 macro, no typed range, and that the generated macro equals
  the last entry of this log.
- **Wave-1 open items (docs/W1_INTEGRATION_REPORT.md) and where they stand.**
  Closed: D062, D063, D065 cited from paper, README and SUMMARY (D072); tag
  statements in the paper appendix, `.zenodo.json` and README corrected and the
  decision range generated (D073; D058 itself is not edited, one sentence is
  superseded); release index regenerated from this branch and the two release
  tools reduced to one engine (D074); legacy seed-521 gate failure diagnosed,
  not fixed (D069); tectonic build exercised (D075); generator-realism lane
  evaluated and merged (D068). Still open: the hand audit of the sampled false
  positives is not done (D064, D071 give the frame and the evidence, a person
  has to judge); no missing cell was measured (D066, D070: no provider
  credential); the GitHub Actions workflow has not been observed running;
  `prereg-v3` is absent from the remote, so the v2.2 freeze is checkable by
  content hash only.

Reversal clause: any lane can be withdrawn by its own reversal clause; its
number is then left unused, not reassigned. Withdrawing D072 also withdraws
the ported clauses and test above, which use its macros. If the integration is
abandoned, the worker branches are unchanged and carry their original
numbering.

## D078 (wave-3 lane `overlay-agent-harness`) — POST HOC: a paired harness for the question D068 left open, agents on overlay worlds (2026-11-30)

D068 proposed five texture corrections and said the claim that matters, that
agents raise fewer false positives on corrected worlds, was untested and
needed its attribution rule fixed before any agent run. This entry adds the
instrument for that test. Post hoc, exploratory, additive; not a registration
and not a generator version.

- **What was added.** `scripts/v3_overlay_harness.py`,
  `tests/test_v3_overlay_harness.py`, `docs/V3_OVERLAY_HARNESS.md`, the
  generated files under `results/v3_overlay/` (design, pool manifest,
  protocol, plan, shard rows and run journal when a run happened, analysis,
  report), and the `overlay-*` Makefile targets.
- **What was not touched.** Nothing under `src/`, no taxonomy, contract,
  registration, registered pool, design, episode row, analysis, table or
  paper source. `scripts/v3_realism_overlay.py` and the D068 audit artifact
  are read, not edited. The agent runner is `scripts/run_v2_ablation.py api`,
  unchanged; the harness writes no episode row of its own.
- **Design.** Seeds 801–860, never used by a pool or a test, carry the
  registered confirmatory defect lists row by row. Every seed is built twice
  from the same defect list: generator 2.2 (control) and 2.2 with the overlay.
  The seed is the unit and the comparison is within the pair, both conditions
  launched together; the earlier rows on seeds 601–660 are a sizing reference
  for the budget and are not compared.
- **Overlay worlds are marked.** Their `world.json` carries a `gen_version`
  that is not 2.2, set on the imported module inside the same context manager
  that applies the overlay and restored on exit, so a lane or merge that
  expects a 2.2 world refuses them (tested against the runner's own check).
- **C5 was not safe as written, and is replaced here.** D068's
  `renumber_world` renumbers 1..N. It was exercised only on worlds whose sole
  defect is `unrecorded_nfe`; in a world that also holds a `sequence_gap`, or
  any defect labelled by a lançamento number, it closes the injected gap and
  leaves labels pointing at old numbers. The harness closes only the numbers
  `unrecorded_nfe` vacated and moves the labels with them
  (`close_collateral_gaps`); a test holds both behaviours. D068 is left as
  written.
- **Rules fixed before any agent row.** `results/v3_overlay/PROTOCOL.json`:
  endpoint (false positives per world as the frozen scorer counts them),
  statistic, interval, verdict wording, eligibility decided at generation by
  the oracle gate, attribution by claimed class only, stopping and missing-row
  rules. `run` refuses unless that file is what the script writes and is
  committed; the journal records the commit.
- **Kept visible.** Pairs the frozen oracle does not fully recover are
  excluded before any run and listed in the manifest with the reason, under
  both conditions, not replaced. The deterministic floors are scored on every
  world of both conditions and reported beside the agent. True positives,
  false negatives and expected loss are reported with the false positives, so
  a cost of the overlay cannot hide behind a lower false-positive count.
- **Not claimed.** Whatever `results/v3_overlay/REPORT.md` says is a pilot:
  one model family, one noise level, one episode per world. It is not
  evidence for or against any registered hypothesis, and no registered
  number is recomputed on overlay worlds. The overlay's description/treatment
  split still has no fiscal review. Numbers live in the generated files, not
  here.

Reversal clause: delete the paths above, the Makefile targets and this entry;
nothing else depends on them. If a v3 generator is registered, the protocol's
rules move into that registration, the corrections move into
`src/malha/forge`, and this harness and its pilot rows are superseded and
labelled as the exploratory run that preceded it.

## D079 (wave-3 lane `hf-determinism-fix`) — the Hugging Face folder holds no build metadata; its bytes are a function of the commit and of gzip's output only (2026-11-30)

Post-freeze change outside the frozen set. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. The one file under `results/`
that changes is the generated `results/provenance/tag_statement.json`, whose
decision-range endpoint follows this log (D073), with its macro in
`paper/tables/provenance_macros.tex`. No episode was run or rescored and no
result number changes. Nothing was uploaded, tagged, deposited or published.
This entry corrects D076 and withdraws one tolerance that D077 added.

- **The defect.** D074 made `build_release.py` write `BUILDINFO.json`, the one
  file it states is not a function of the commit: Python version, zlib version
  string, the checked-out revision and the tag audit of the building clone.
  D076's Hugging Face builder copied the whole release directory, so that file
  was inside the folder: listed in `MANIFEST.json` with its size and digest,
  hashed in `SHA256SUMS`, and summed into `totals.bytes`, which the generated
  card prints. The card, the manifest and the checksum list therefore changed
  with the clone and the interpreter. D077 (b) loosened the rebuild test to
  skip that manifest entry, but the test compared the card first, so on any
  clone whose tags, checked-out revision or zlib version string differed from
  the building one, `tests/test_hf_artifacts.py::test_committed_index_rebuilds_from_its_commit`
  failed and `make validate` stopped at the test step. Reproduced on this
  lane's clone before the change: the archives rebuilt to the committed
  digests and the card still differed.
- **The rule chosen: the stricter one.** The folder is a function of the
  source commit and of the bytes gzip writes for the tar streams, and of
  nothing else. `BUILDINFO.json` is moved out of the folder before anything is
  counted or hashed, written beside it as `<folder>.BUILDINFO.json`, and, with
  `--index`, copied into the committed index, where no check reads it as an
  input. `verify` refuses a folder that holds a `BUILDINFO.json` even if the
  manifest, card and checksums were rewritten to agree with it, and now also
  checks that the byte and file totals are the sums of the listed files. The
  alternative, keeping a normalised copy in the folder, was not taken: any
  field worth keeping (Python, zlib string) varies between machines that write
  identical archives.
- **The remaining machine dependence is named, not hidden.** The `.tar.gz`
  bytes follow gzip's implementation, and with them the sizes and digests that
  quote an archive. `MANIFEST.json` lists those files and manifest fields
  under `determinism`, and carries `commit_invariant_sha256`: the digest of the
  manifest with exactly those fields removed. It is the value to compare
  between machines whose gzip output differs; `verify` recomputes it.
- **No tolerance left in the tests, and `hf-check` is not weakened.** The
  rebuild test compares the commit-invariant view on every machine with no
  entry excepted, and all four index files byte for byte whenever the archives
  agree. `verify --index` still fails on any byte difference from the committed
  index; it now adds one line saying whether the difference is confined to the
  gzip-dependent fields or reaches commit-determined content. Mutation tests
  (`tests/test_hf_artifacts.py`): a tag added to the building clone, a later
  revision checked out, and another reported Python and zlib version string
  change no byte of the folder; another gzip level changes exactly the
  declared files and leaves the invariant digest; a one-byte change to a
  committed file, loose or bundled only, changes the invariant digest;
  single-field manifest mutations each change it; a re-inserted
  `BUILDINFO.json`, a stale invariant digest, a wrong byte total and the old
  schema are each refused.
- **Schema and index.** The manifest schema is `malha-hf/2`; a `malha-hf/1`
  folder no longer verifies. `release/hf-v2.2/` is rebuilt under the new
  schema from the commit that carries this entry; the commit that stores the
  index is its child. Sizes, counts and digests are in that index and are not
  repeated here. The dry-run plan files are regenerated against it.
- **Limits.** Agreement of archives across gzip implementations is not
  claimed and was not measured on a second machine; the gzip-differs branch is
  exercised only by changing the compression level on one machine.
  `v2.2/release/README.md`, written by `build_release.py`, still names
  `BUILDINFO.json` in its file table although the Hugging Face folder does not
  carry it; the card says so. `release/v22-exploratory/` (D074) is unchanged
  and still describes the earlier commit, and `build_release.py` is unchanged.
  The upload has still never been executed.

Reversal clause: restore `scripts/build_hf_artifacts.py`,
`tests/test_hf_artifacts.py` and `release/hf-v2.2/` from the parent of this
change and keep this entry; the D077 (b) tolerance then returns with the
fresh-clone failure it does not prevent. If a folder of schema `malha-hf/1`
was ever published, keep its index beside the new one rather than rewriting it.

## D080 (wave-3 lane `full-green-ci`; entry written by the integration) — validation receipt per step, workflow on the hillclimb branches, and a record of what GitHub Actions was seen to run (2026-11-30)

Post-freeze entry. The lane wrote no entry of its own (its
`docs/CI-COVERAGE.md` said so); the integration writes this one from the lane's
files and gives it the number of its place in the merge order. Nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input is edited. No episode was run and no number of the
paper changes. Numbers are not repeated here; they are in `results/ci/`.

- **What was added.** `scripts/ci_validate.py` (`run`, `check`, `observe`,
  `summary`), `tests/test_ci_validate.py`, the Makefile targets `ci-receipt`,
  `ci-receipt-check` and `ci-observe`, `docs/CI-COVERAGE.md`, and the files
  under `results/ci/`. `.github/workflows/repro.yml` now runs on pushes to
  `hillclimb/**` with full history and calls `ci_validate.py run --tier
  extended`.
- **Why.** `make validate` stops at the first failing prerequisite, and the
  wave-2 report could record only that one test failed, not which (D077 and
  `docs/W2_INTEGRATION_REPORT.md`). A receipt runs every step of a tier as its
  own command, never stops at a failure, and names failing and skipped tests.
  No step is a weaker form of a gate: the `validate` tier is the four
  prerequisites of `make validate` in order, and a test holds that equality.
- **What a receipt is evidence of.** A receipt records the commit it ran on and
  a hash of the tracked tree without `results/ci/`. `make ci-receipt-check`
  fails unless every receipt under `results/ci/` is green and that hash equals
  the one of HEAD. A receipt is therefore committed after the tree it
  describes and can only be followed by commits that change `results/ci/`.
- **What was observed on the lane.** GitHub Actions ran the workflow on the
  lane branch. The receipt of its first run is red with one failing test,
  which it names; that is the failure wave 2 could not name, and D079 removes
  its cause. The lane itself had no green run, hosted or local.
- **Limits.** The hosted runner uses the Python patch release it finds, which
  the receipt records. `arxiv-check` is not asked of the hosted runner (it
  needs TeX). The observation file is what the GitHub API returned at one
  moment. Whether the receipts committed on the integrated branch are green
  is stated by `make ci-receipt-check`, not by this entry.

Reversal clause: delete `scripts/ci_validate.py`, its test, the three Makefile
targets, `docs/CI-COVERAGE.md` and `results/ci/`, and restore the previous
`.github/workflows/repro.yml`; `make validate` is unchanged by this entry and
remains the exit condition.

## D081 — missing cells: guard hardened, four cells measured post hoc outside the sealed inputs (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited (`results/v22/episodes_v22.jsonl`,
`results/v22/episodes_frontier.jsonl`, the design, provenance and contrast
files) and no file under the lane directories `results/v22/glm_agent_shards`,
`results/v22/frontier_shards` or `results/v22/vlm_ocr_shards` is written. No
registered point, interval, decision or status changes, and no table, macro or
sentence of the paper or the README cites the new rows. Numbers are not
repeated here; they are in the generated files named below.

- **Why the rows live apart.** D066 and D070 had the resume append to the lane
  directories. `scripts/rebuild_v22.sh` merges those directories into the two
  sealed episode files, so a completed cell would have changed a sealed input
  on the next rebuild. Since this entry the resume writes under
  `results/v22/missing_cells/measured/`, mirroring the lane layout. A lane that
  had started is copied there once before its first launch (journalled as
  `seeded_from_lane`), so the unchanged runner skips what the lane finished;
  the lane file keeps its bytes. `docs/V22_MISSING_CELLS.md` counts lane and
  post hoc rows together, each row once.
- **What was measured, on 2026-11-30, with the credential already present in
  the environment** (never printed or written; `tests/` check the wrapper
  never echoes it). Through `scripts/v22_missing_cells.py run`, which launches
  the unchanged runners: the three subtle-slice `noisy_scan` agent cells of
  PRE-REGISTRATION-V3 section 3 (`agent_v2_fixed`, `agent_v2_vlm`,
  `agent_v2_vlm_book4`, all `+glm-flash`; secondary under section 8), and the
  transcripts the lane had not obtained for `vlm/v22_subtle/noisy_scan`. From
  the completed transcript cache, `scripts/run_vlm_ocr_floor.py eval` scored
  `ocr_rules_vlm` and `ocr_rules_book4_vlm` with no model call. Counts, token
  totals, timestamps, means and paired contrasts:
  `results/v22/missing_cells/MEASURED.json` and
  `docs/V22_MISSING_CELLS_MEASURED.md`, written by
  `scripts/build_v22_missing_cells_measured.py`. The caps given, what each
  batch was charged and what it measured, and the commit each run started
  from are in `results/v22/missing_cells/run_journal.jsonl`. No world was
  retried and no error row was written in these runs; the journal and the
  shard files are the evidence for that sentence.
- **Evidential status.** Post hoc and secondary. The rows were drawn after the
  registered analysis had been read, on a later date than the registered cells
  of the same arms, k = 1, on a 30-world slice. The report applies the
  registered confirmatory `noisy_scan` arm pairs to the subtle slice with the
  registered scorer modes and bootstrap, unadjusted, and draws no decision.
  Section 8 says such cells are reported in full and never used to declare
  support; that stands. Favourable and unfavourable rows are both in the
  generated table and none is selected.
- **Worlds.** The pool worlds are not in the tree. They were regenerated on the
  measuring machine with `scripts/verify_pool_repro.py --keep` into a
  gitignored scratch directory, and linked into `results/v22/pool` only after
  every world matched its committed `POOL_MANIFEST.json` hash. The subtle
  `noisy_scan` pool was regenerated by calling that script directly, before
  the `prepare` subcommand existed, and linked by hand after it reported all
  worlds matching; `prepare` does the same two steps. As a second check the
  scoring pass re-scored the reference floors on the regenerated worlds, and
  the report counts how many of those rows are identical to the sealed ones.
- **Guard changes** (`scripts/v22_missing_cells.py`, tests in
  `tests/test_v22_missing_cells.py`, no model call in any test): (a) each unit
  of the next batch is charged at the larger of the reference maximum and the
  largest unit this invocation measured in the cell, times `--headroom`
  (default 1, refused below 1); the first batch of a cell is still charged
  from the reference alone, so the bound on overshoot remains one batch; (b)
  the journal brackets every invocation with `start` and `end` rows carrying a
  run id, the caps, the commit and the open counts, and each batch row records
  charge and measurement, so a killed run is recognisable and the next
  invocation resumes from the files alone; (c) `prepare` as above; (d)
  `scripts/v22_missing_cells_cloud.sh` runs environment, pool preparation,
  dry run, guarded run and recount in order, refuses before installing
  anything when the credential is absent, and commits nothing.
- **Still unmeasured** (listed, with counts, in `docs/V22_MISSING_CELLS.md`):
  `vlm/v22/mild_scan`; the two non-registered `deepseek` frontier cells, which
  have no list price and need the regenerated confirmatory `noisy_scan` pool;
  and the legacy-pool hybrid cell, whose pool is not in the tree and has no
  committed manifest to regenerate against. Nothing is claimed about them.
- **Not done.** The new rows are not merged into any sealed file, not added to
  the Hugging Face or arXiv packages, and not cited in the paper. Doing any of
  that needs its own entry.

Reversal clause: delete `results/v22/missing_cells/measured/`,
`results/v22/missing_cells/MEASURED.json`,
`docs/V22_MISSING_CELLS_MEASURED.md`, the builder and its test, and rerun
`scripts/v22_missing_cells.py plan`; the ledger then shows the cells open
again and every sealed and registered artifact is as it was, since none was
touched. The guard changes can be withdrawn separately by reverting
`scripts/v22_missing_cells.py` to D070; the post hoc rows stay readable
because they are plain runner output. If a later decision promotes these rows
into a merged episode file, it must label every affected table post hoc and
say that the cells were drawn on a different date from their arms' other
cells.

## D082 (wave-3 lane `fp-audit-instrument`) — POST HOC: the false-positive hand audit gets a review instrument: readiness check, checklists, a rehearsal without verdicts, a terminal loop and a reconciliation lock; still no human verdict (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. `scripts/build_v22_fp_audit.py`, `scripts/build_v22_fp_evidence.py`,
`scripts/check_v22_fp_verdicts.py`, the D064 population, sample, sheets, key,
report and tables and the D071 evidence are byte-identical to before. No
episode was run or rescored and no reported number changes. Numbers are not
repeated here; each bullet names the artifact that holds them.

- **What was open.** After D071 a reviewer had evidence sheets and a checker
  for a returned CSV. Nothing said whether the evidence of every sampled item
  was complete enough to judge from, or how many items need a scan image or a
  search in the world's files. The reviewer still filled a CSV of the whole
  sample by hand. There was no way to practise that did not mean reading a
  sampled item before judging it. For two raters there was a blank worksheet
  and no rule about what happens to the independent verdicts once the two
  people talk.
- **What is added.** `scripts/fp_review.py`, with these commands.
  `readiness` recomputes from the blind sheet and the evidence whether each
  sampled item has its evidence, and what judging it requires
  (`results/v22/fp_audit/instrument/READINESS.json`, `READINESS.md`,
  `checklists.jsonl`); with `--pool` it compares every scan image named by
  the evidence with the regenerated world by SHA-256. `checklist` prints the
  steps of one item. `rehearse` is the review loop with no verdict. `review`
  takes a person through the sheet at a terminal and writes their CSV and a
  session log. `attest` asks the attestation questions. `status` prints
  progress as counts. `reconcile lock|open|check` is the two-rater workflow.
  `scripts/build_v22_fp_rehearsal.py` builds the practice items
  (`results/v22/fp_audit/rehearsal/`). `docs/FP_AUDIT_INSTRUMENT.md` is the
  workflow; `tests/test_v22_fp_instrument.py` covers it. The offline checks
  run from `scripts/rebuild_v22.sh`.
- **Fixed by this entry, before any verdict exists.** (a) The practice items:
  false positives outside the D064 sample whose world (pool, seed) no sampled
  item uses, the first `N_PRACTICE` by SHA-256 over the seed string
  `malha-v22-fp-rehearsal-1`. (b) A person rehearses on practice items only.
  (c) The independent sheets are locked by hash before reconciliation and are
  never edited by it; κ and the D064 estimate are computed from them as
  locked. (d) A resolution names both raters or a third person; one rater
  alone cannot resolve; an item may stay unresolved. (e) Resolved codes are
  reported beside the independent ones and are not fed to
  `build_v22_fp_audit.py`. (f) The OCR-confidence value below which the
  checklist says not to rely on the OCR text (`OCR_LOOK_TWICE`); it changes a
  sentence on a checklist and nothing else.
- **Blinding.** `fp_review.py` reads the blind sheets, the D071 evidence, the
  cell names of `fp_audit.json` and, for `review`, `status` and `reconcile`,
  the sheets under `verdicts/` it was asked about. It does not read
  `sheets/key.csv`, `fp_population.jsonl` or a world's truth files; a test
  observes the files opened by `readiness` and the program walk. The practice
  builder does open `fp_population.jsonl`, which the D071 builder does not:
  it copies the eight blind fields of the practice items and reads `sampled`;
  a test checks its outputs for arm and category strings. Practice items
  remain in the population as unsampled members of their strata; the sample,
  the weights and the estimate are unchanged.
- **What this is not.** No verdict was entered, by a person or a program:
  `verdicts/` and `reconciliation/` hold only their READMEs, `fp_audit.json`
  says `not_done`, the tables print "not audited". No reviewer has rehearsed;
  `rehearse --auto` is a program taking each item through the rendering and
  answering nothing. The tests drive the loop with scripted input and codes
  chosen by position in temporary directories, as the D071 tests do; they show
  the files are well formed, not that a person can use the tool or that it
  does not steer. The readiness counts describe the reviewer's work over all
  items together; they are not by arm and are not an estimate of how many
  claims are true. The terminal check on `review` and `attest` stops a
  pipeline, not a determined program: the attestation is a statement by the
  person filing it.
- **Limits.** Whether the scan images of a regenerated pool equal the hashes
  in the evidence is checked by `readiness --pool`; what was observed on this
  branch is in `docs/W3_FP_AUDIT_INSTRUMENT_REPORT.md`, not in a committed
  result file, because it depends on a scratch pool. The proposed
  `evidence_checked` text makes agreement easy; a step answered "y" is the
  reviewer's statement. The practice items are few, are not a sample, and do
  not have the sample's mix of noise levels and classes.

Reversal clause: delete `scripts/fp_review.py`,
`scripts/build_v22_fp_rehearsal.py`, `results/v22/fp_audit/instrument/`,
`rehearsal/` and `reconciliation/`, `docs/FP_AUDIT_INSTRUMENT.md`, the test,
the five lines in `scripts/rebuild_v22.sh`, the two Makefile targets and the
paragraphs added to `docs/FP_AUDIT.md`, `docs/FP_AUDIT_REVIEWER.md` and
`verdicts/README.md`; D064 and D071 are then as they were, and a CSV filled by
hand remains valid throughout. If a completed sheet or a rehearsal log shows
that the checklist, the letter prompt or the proposed `evidence_checked`
steered verdicts, the affected part is withdrawn by a dated entry and the
sheet is reported with the tool it was filled with. If the practice rule must
change after someone has rehearsed, the old practice set is kept beside the
new one. If resolved codes are ever used in an estimate, that is a new entry
under the reversal clauses of D057 and D058, with rule (e) superseded there.

## D083 (wave-3 lane `preregv3-provenance`) — POST HOC: the `prereg-v3` record gets a proof that needs no git and no remote, an owner runbook, and a wording gate; nothing was tagged and the date is still not checkable (2026-11-30)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, no date was set by hand, and nothing was sent to a
timestamping service, a deposit or a venue.** Counts are in the generated
files named below, not here.

- **The gap.** D060 and D073 established that `prereg-v3` is absent from the
  clone and from the remote and that only its recorded content hashes can be
  checked. Three things were still open. (a) That check ran through the git
  binary inside a clone, so a reader of an archive could not make it. (b) The
  tag audit did not compare a tag named `prereg-v3` with the recorded tag
  object: a tag created later under that name, with any date written into it,
  would have been reported as present. (c) Two sentences in the body of the
  paper said without attribution that the registration was frozen before the
  pools existed, which is the one thing the evidence does not carry.
- **What was built.** `scripts/prereg_v3_proof.py`, standard library only.
  `verify` recomputes the recorded hashes (registration SHA-256, registration
  and contrasts git blob identifiers, the three design digests as embedded and
  as recomputed) and the links between the record and the pool artifacts
  (pool manifests name the recorded design digests and cover the designs'
  seeds; the committed regeneration report; the authors' generation-state
  file). It writes `results/provenance/prereg_v3_proof.json`,
  `paper/tables/prereg_v3_proof_macros.tex` and the generated block of
  `docs/PREREG_V3_TAG_RUNBOOK.md`. The proof file has no clock, no commit and
  no path of the machine in it, so every clone and every archive of the same
  tree produces the same bytes.
- **Evidence levels.** `content_hash_only` is where the tree stands.
  `recorded_objects_verified` is reachable only by the owner: `export` reads
  the recorded tag, commit and tree objects from the repository that still
  holds them into a bundle, and `verify` then recomputes the recorded
  identifiers from the bundle and walks the recorded tree to the registration,
  the contrasts and the designs. That would show the recorded identifiers name
  this content. **Neither level is a date**: times inside git objects are
  written by the machine that makes them. The proof file says so in
  `not_shown` and `date_statement`.
- **Against a false tag.** `verify --check` fails when a tag named `prereg-v3`
  exists in the clone and is not the recorded object, and `export` refuses a
  repository whose tag is not the recorded object. The runbook lists what must
  not be done (a recreated tag, a date set by hand, a signature added to the
  old tag, a rewritten history, an edited record) and the three owner cases:
  the tag still exists (commit the objects, or push the original object with
  the disclosure that entails), a present-day signed attestation under another
  name whose message the script prints from the record, and the tag object is
  lost. None of them was executed.
- **Wording.** `verify --check` reads the paper, `.zenodo.json`,
  `CITATION.cff`, `llms.txt`, `README.md`, `docs/PROVENANCE.md`, the blog and
  the dataset, environment and reproduction documents. In a sentence that
  names the v3 registration it refuses an order in time without attribution
  and refuses "immutable", "timestamp", "public registration", "signed", "the
  tag proves" and "independently verifiable" unless negated. It found the two
  sentences of (c); both now say it is the authors' statement and point to the
  appendix. The appendix paragraph on v2.2 registration provenance carries the
  generated sentence `\prvThreeEvidence` and names the runbook. The gate is
  wired into `make provenance-gate`, and so into `make validate`.
- **Why this is post hoc and what it does not change.** The registration, the
  record, the designs and every measurement were already in the tree this
  entry was written on and are untouched. The entry adds checks and wording around them. It
  strengthens no claim about timing; it removes two sentences that claimed
  more than could be checked.
- **Limits.** The wording gate matches sentence shapes: a claim worded
  otherwise, or split so that one sentence names the registration and the next
  gives the date, passes. Git identifiers are SHA-1; the proof relies on
  nobody having built a collision for these objects. A verified bundle would
  speak for the committed content of the recorded tree, not for the working
  directory beside it. The links to the pools bind content and, the generator
  being deterministic, say nothing about order. The object path of the
  verifier is exercised on objects made by the tests and on the tags this
  clone holds, not on the recorded `prereg-v3` objects, which nobody but the
  owner has. The regeneration report is read, not rerun, by this script.

Reversal clause: to withdraw, delete `scripts/prereg_v3_proof.py`, its test,
`results/provenance/prereg_v3_proof.json`,
`paper/tables/prereg_v3_proof_macros.tex`, `docs/PREREG_V3_TAG_RUNBOOK.md`
and the `Makefile` line, remove the `\input` and the `\prvThreeEvidence`
sentence from the paper, and keep this entry; the two attributed sentences
should stay, since the unattributed ones were not supportable. If the owner
supplies the object bundle or pushes the original tag, rerun the steps of the
runbook's last section and report the new level as new, in a new entry.

## D084 (wave-3 lane `seed521-v3-design`) — POST HOC: the aggregate-row oracle check and per-injector streams are prototyped outside `src/` and measured; neither is adopted (2026-11-30)

Post-freeze entry, design only. No frozen file is edited: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. The oracle that gates every committed result is
the frozen one. No gate file is rewritten, no episode was run or rescored and
no reported number changes. Every reading below is a field of
`results/v3_design/seed521_design.json`, written by
`scripts/v3_seed521_design.py build`; the artifact is cited instead of the
value wherever a value could go stale. The note is `docs/V3_SEED521_DESIGN.md`.

D056 requires the aggregate-row check to be fixed in a dated entry, with the
gate at 100% on a smoke range, before any world of a new registration is
generated; D069 adds one stream per injector. This entry is the design for
both and the evidence for and against it. It is not the fix: that is an edit
under `src/` and a generator version bump, which this entry does not make.

- **Proposed rule `INV-J100-AGG`.** A J100 row on a synthetic I050 account
  must equal the debit-positive sum of the December I155 closings of the
  analytic accounts below it (`COD_CTA_SUP` chain). The reference is I155 and
  not the J100 rows below, so a broken row is cited once at any level.
  Rebuilt `clean` with the frozen generator, the frozen gate equals the
  committed one world by world on both 2.2 slices
  (`aggregate_invariant.gates.*.frozen_gate_equals_committed_clean_gate_per_world`)
  and fails where D054 and D069 say it fails (`frozen_oracle.failing_seeds`).
  Frozen plus proposed recovers every injected defect on the five pools tried
  (`proposed_oracle.failing_seeds`), reports the injected amount as the gap,
  and emits no J100 finding on a row nobody broke
  (`j100_findings_not_on_an_injected_row`, `silence`). With every candidate
  row of a world broken in turn by the frozen injector, the frozen rule cites
  the analytic rows and none of the synthetic ones
  (`every_candidate_row_broken_in_turn`).
- **A generator fault found on the way, not fixed.** `forge.ledger.j100_rows`
  adds nature-signed balances, so a contra account is added to its aggregate
  instead of subtracted. No 2.2 world has a contra balance. A legitimate
  depreciation entry makes the proposed rule fire on a world with no defect
  while the frozen engine stays silent
  (`aggregate_invariant.contra_account_counterfactual`). The rule must not be
  adopted without that fix. Also recorded: the J100 injector can produce a
  break that changes nothing on a row of a few centavos (counted in
  `breaks_that_change_nothing`), and `engine/invariants.py` names an
  `INV-J150-RESULT` in its docstring that has no code.
- **Proposed streams.** `Random(f"{seed}:inject:classes")` for the class draw
  and `Random(f"{seed}:inject:{class}:{k}")` for the k-th injection of a
  class. The prototype's orchestrator, fed the one shared stream, returns the
  frozen `inject`'s defects and books
  (`per_class_streams.orchestrator_fed_the_shared_stream_equals_frozen_inject`).
  What the scheme buys is draw isolation: an injector that takes one more draw
  after its work moves no other class's defect
  (`one_injector_takes_one_more_draw_after_its_work`). What it does not buy is
  state isolation: injectors still interact through the world they mutate, and
  the artifact reports, for both schemes, how many other-class defects move
  when the extra draw comes before the work and when a class is removed from
  the list (`one_injector_takes_one_more_draw_before_its_work`,
  `one_class_removed_from_the_list`).
- **Seeds 8001–8060 are spent.** They were used to shape this design. A later
  registration must not draw confirmatory seeds from them
  (`inputs.design_seed_range_spent`); this is added to D056's list.
- **Status of seeds 601–660: unchanged.** D056 rejected re-gating that pool
  with an amended oracle. The prototype is such an oracle; its reading on
  601–660 is a design check and confers nothing. The pool stays exploratory.
- **Migration and registration consequences** are §5 and §6 of the note:
  adoption rotates every pool (new `GEN_VERSION`), the deterministic floors
  change with the engine, the committed pools reproduce from their own source
  only, and a `prereg-v4` guard should state row coverage and run the gate at
  generation.

Not done, and not claimed:

- The fix. `src/` is as it was; `make validate` gates the frozen oracle.
- Any arm, floor or agent on any world built here. Worlds with per-class
  streams are worlds of a generator that does not exist.
- `mild_scan` and `noisy_scan`. Worlds were built `clean`; the gate reads the
  book files and the perfect OCR cache.
- The ledger fix, the no-op guard and a J150 rule: named, not prototyped.

Tests: `tests/test_v3_seed521_design.py` (prototype equals the frozen code
where it says it does; seeds 521, 635 and 647; every candidate row of one
world; silence; the contra-account reading; draw isolation; the artifact's
readings). `make seed521-design-check` rebuilds the artifact and fails on
drift (minutes).

Reversal clause: if the rule is found to fire on a defect-free world the
frozen generator can produce, or to miss a `j100_vs_i155_break` it injects,
the "recovers every injected defect" reading is withdrawn and this entry is
amended by a dated entry. If a clone does not rebuild the artifact
(`build --check`), the readings are withdrawn for that clone's platform.
Removing the script, the test, the note and the artifact restores the
previous state; no registered artifact depends on them.

## D085 — paper preflight: a generated report, three navigation corrections, deposit references regenerated (2026-11-30)

A final read of `paper/malha.tex` and `paper/malha.pdf` was done as a program
plus a look at every rendered page. Nothing was submitted, uploaded, deposited
or tagged. No result, interval, decision, status or sentence about a result
changed; no file under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`,
`PRE-REGISTRATION*` or the sealed result inputs was touched. Under `results/`
one generated line changed: `results/provenance/tag_statement.json` records the
last entry of this log, which is now this one.

- **The check.** `scripts/paper_preflight.py` writes `paper/arxiv/PREFLIGHT.json`
  and, from it, `docs/PAPER_PREFLIGHT.md` (`make paper-preflight`,
  `make paper-preflight-check`). It compares title, authors, ORCIDs, date,
  licences, keywords and references between the source, the PDF, `CITATION.cff`
  and `.zenodo.json`; checks that every generated macro used is defined once in
  a generated file and that every generated table the source reads equals its
  copy under `results/`; checks the appendix guide against the floats of the
  appendices and, after a build, every caption against the page its reference
  prints; reads the build log, the fonts, the page sizes and the rendered
  margins; and compares the arXiv manifest and the release indexes with the
  paper in the tree. Its static part runs in `make validate` through
  `tests/test_paper_preflight.py`. It reads no result number.
- **What it found and what was changed.**
  (1) The appendix guide said it lists every appendix table and figure and
  omitted three tables (`tab:provtags`, `tab:v22fpcells`, `tab:v22fpbound`);
  three rows were added. (2) Two unnumbered headings, the disclosures section
  and the reference list, had no PDF bookmark; both now have one. (3) One
  caption set accented text inside `\mathrm`, which LaTeX warns about; it now
  uses `\text`, as the other occurrences do. (4) The `references` of
  `.zenodo.json` named authors and titles for five entries that differ from
  `paper/refs.bib`, whose header says those five were re-checked against
  arxiv.org, and two arXiv identifiers were missing from
  `related_identifiers`; both fields are now written from `refs.bib` by
  `scripts/paper_preflight.py --write-zenodo` and checked against it.
  The PDFs, the arXiv manifest and the provenance macros (the decision range
  now ends at this entry) were rebuilt.
- **What it found and what was not changed.** The paper's own abstract is longer
  than arXiv's abstract field accepts; the report measures it and measures the
  shorter abstract already in `CITATION.cff`, which fits. Which text goes in
  the field is the authors' choice and none was written here. Negative numbers
  in several generated tables are set with a hyphen where the prose macros use
  a minus sign; changing that would change generated table files that the
  reproduction check and the release indexes hash, for no change in content,
  so it is reported per page and left. Macros that are generated and unused,
  and three generated files the source does not read, are listed.
- **Limits.** The release index and the Hugging Face index name the commit they
  were built from; `paper/` has changed since, and the report lists the files.
  They were not regenerated in this entry. Compilation on arXiv's TeX Live was
  not run. The margin check renders at low resolution and bounds ink, not
  legibility. The v1 tables with no generator header are not re-derived.

Reversal clause: revert the five edits to `paper/malha.tex` and the two fields
of `.zenodo.json`, rebuild the PDFs and `paper/arxiv/MANIFEST.json`, and remove
the script, its test, its two outputs and the two Makefile targets. No result
depends on any of it.

## D086 (wave-3 lane `adversarial-v22`) — POST HOC: a rule that opens no scan is scored on the delivery-cutoff class; the registered H5 margin is matched by a positional guess (2026-11-30)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`, and no
sealed result input. No episode was run, rerun, dropped or rescored; no
registered point, interval or decision changes. Numbers are not repeated here;
they are in `results/v22/posthoc_positional/positional_guess.json` and its
generated `SUMMARY.md`.

- **The hole.** The paper's limitations said that in the regenerated worlds the
  `scan_cutoff_delivery` defect always sits on one of the later delivery slips
  by document number, "a positional prior an agent could use without reading
  the scan; whether any arm does was not tested". The cause is in the frozen
  generator: `plan_scans` gives every world four delivery slips, two drawn from
  December sales, and `_inj_scan_cutoff_delivery` picks a December slip. The
  class carries the whole registered H5 margin (D058), so an untested prior on
  it is an untested alternative reading of the one registered contrast that
  favours an agent.
- **What was done.** `scripts/posthoc_positional_guess.py` defines a rule
  outside `src/` whose only input is the list of scan file names of a world
  (`results/v22/merged/SCAN_INVENTORY.json`). It raises the class on the last
  delivery slip (`last1`) or the last two (`last2`) by file name, in every
  world. The counterfactual arm is the committed findings of a frozen floor
  plus those guesses, scored through the registered scoring path
  (`build_v2_tables._score_row`, `build_v22_tables.paired_stats`) on committed
  rows. No world is read, so any clone rebuilds it; `--check` compares the
  committed outputs with a fresh build.
- **What it found (directions only).** (a) On the H5 cell `last2` finds every
  defect of the class and, added to the frozen strong floor, leaves the H5
  contrast not resolved in the primary cell and in every registered price
  cell; in none does it favour the agent. The guess is worth to the floor
  nearly what the date parser of D065 was worth, without parsing anything.
  (b) No agent arm scored that way: the guess needs dozens of false positives
  of the class per cell and no agent arm has more than a handful. (c) Where a
  floor already reads the stamp, the guess only adds false positives and costs
  it; where a floor opens no scan, it pays. (d) On the legacy pool the number
  of delivery slips in a world coincides with the presence of the defect; this
  is reported as a count and was not priced.
- **What it means.** The finding is about the instrument, not about the
  agent. With a miss priced at the statutory exposure and a false positive at
  the registered rework price, and with a scan plan that leaves two candidate
  slips, a bet on position is profitable and the loss does not separate an arm
  that reads the stamp from one that guesses. H5 as registered stands; what is
  withdrawn is any reading of its margin as the price of reading.
- **Limits.** Post hoc: the rule was written after the prior was found by
  inspecting the pools, and both variants were looked at before the artifact
  was committed. One class; the candidate sets of the other scan classes
  (lodging receipts, creditable purchase DANFEs) were not examined. The guesses
  are scored without the Trust Ledger an agent arm runs under. No trajectory
  is committed, so whether the prior shortened an agent's search is not
  observable.
- **Consequence for a later registration (adds to D056 (c)).** Before any
  world of a new range is generated: make the defect slip exchangeable with
  the other slips of its type (or plan enough eligible slips that the best
  position rule is at chance), and register a position-only guess per scan
  class as a floor next to `flag_everything`.
- **Where it is carried.** `paper/malha.tex` (abstract, one paragraph and
  Table `tab:v22positional` in the v2.2 section, the limitations sentence that
  said "not tested", the conclusion, the appendix list), through generated
  macros `paper/tables/v22_positional_macros.tex`; `docs/HANDOFF.md`,
  `README.md` and `docs/RED-TEAM.md` point to the artifact without figures.
  `scripts/rebuild_v22.sh` runs the builder; `tests/test_posthoc_positional.py`
  checks the rule's inputs, the unchanged registered H5, the directions the
  prose states and the macros.

Reversal clause: delete `scripts/posthoc_positional_guess.py`,
`results/v22/posthoc_positional/`, the two generated files under
`paper/tables/`, the test, the rebuild line and the paper passages that use
`\vpp` macros, and restore the limitations sentence. If a registered pool
later shows the prior absent or the guess unprofitable, this entry stays as a
record of the regenerated pool only.

## D087 — wave-3 integration: nine lanes merged, one not merged, entries renumbered (2026-11-30)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. The integration ran no episode and rescored none;
no registered point, interval, decision or status changes. Numbers are not
repeated here. Nothing was tagged, uploaded, deposited, submitted or opened as
a pull request. What was validated on the integrated tree, and what was not,
is in `docs/W3_INTEGRATION_REPORT.md` and in the receipts under `results/ci/`.

- **What was merged.** As merge commits on `hillclimb/w3-integrated-malha`,
  each from the wave-2 head (`228bb9ba`): `overlay-agent-harness`,
  `hf-determinism-fix`, `full-green-ci`, `missing-cells-depth`,
  `fp-audit-instrument`, `preregv3-provenance`, `seed521-v3-design`,
  `paper-final-read`, `adversarial-v22`.
- **Renumbering.** Nine lanes appended an entry numbered D078 and one
  (`full-green-ci`) wrote none but used the number in its files. None edited
  an earlier entry. By the D067 rule they are numbered in merge order: D078
  overlay-agent-harness (unchanged), D079 hf-determinism-fix, D080
  full-green-ci (entry written here), D081 missing-cells-depth, D082
  fp-audit-instrument, D083 preregv3-provenance, D084 seed521-v3-design, D085
  paper-final-read, D086 adversarial-v22. The overlay lane keeps D078 because
  its protocol file carries the number and was committed before its agent
  rows; its run journal names that commit, so its bytes are left alone. For
  each other lane the number was changed in the files that lane added or
  changed, in one commit on top of the lane head before the merge, and the
  generators were rerun at the integrated head. Two files are exempt and keep
  the lane's `D078` label: `results/ci/github_actions_receipt.json` and
  `results/ci/github_observation.json` as the lane committed them are records
  of a hosted run and are not edited; they are replaced only by a later
  observation.
- **Not merged: `hf-release-execute` (worker head cd3ccb56).** It adds an
  index freshness check and a one-command publish path to
  `scripts/build_hf_artifacts.py`. It was written against the `malha-hf/1`
  folder that still holds `BUILDINFO.json`: its comparison of a rebuild with
  the committed index tolerates machine-dependent bytes by a key list, and
  `--accept-machine-bytes` rewrites the index. D079 removes that file from the
  folder and compares the whole folder, so the two change the same functions
  in opposite directions and the publish check would have to be rewritten
  against the D079 digest, which is new work, not a merge. By its own entry
  the lane's head fails `make hf-fresh` and one test, its index refresh did
  not complete, and no command of its plan was accepted by the real hub. Its
  entry is not in this log and has no number. Worth porting later: the
  freshness check, the round trip against the local `SHA256SUMS`, and the
  blocker that the source commit be reachable on GitHub.
- **Conflicts.** `docs/DECISIONS.md` (appends, kept in merge order).
  `Makefile` (targets of six lanes combined; `validate` keeps every gate and
  `provenance-gate` gains the D083 proof check). `paper/malha.tex` merged
  without conflict from D083, D085 and D086. Generated files that several
  lanes rebuilt (both PDFs, `paper/arxiv/MANIFEST.json`,
  `paper/tables/provenance_macros.tex`,
  `results/provenance/tag_statement.json`) were regenerated at the integrated
  head, not taken from a lane.
- **Wiring between lanes.** D081 says the rows measured after the freeze are
  not added to the Hugging Face package. The D076 builder copies
  `results/v22/` as loose files, which would have included
  `results/v22/missing_cells/measured/`. That prefix is added to the builder's
  skip list, so no loose copy of it is made. The bundles are archives of the
  whole commit and do contain those files, as they contain every tracked
  file; the statement in D081 holds for the loose, viewer-readable copies
  only. Second, the D070 backtest took its prefix shares from the plan's
  current counts; with a cell completed by D081 the share became one, the
  target empty, and the script raised (two tests failed on the merged tree,
  and on the lane). It now takes the shares from the lane files as sealed, so
  its backtest rows are unchanged and its list of open cells loses the four
  cells that are no longer open. Removing the completed cell's share instead
  would have narrowed the range reported for the cell still open; that was
  not done.
- **Regenerated at the integrated head.** The decision-range macro and tag
  statement (D073), the prereg-v3 proof files (D083), the PDFs, the arXiv
  manifest (D075), the paper preflight (D085), the release index (D074) and
  the Hugging Face index under schema `malha-hf/2` (D079). The last two name
  the commit they were built from, which is an ancestor of the commit that
  stores them.
- **Wave-2 open items (docs/W2_INTEGRATION_REPORT.md) and where they stand.**
  The unnamed failing test of the wave-2 head is named (D080) and its cause
  removed (D079). The GitHub Actions workflow was observed running (D080).
  Four of the eight unmeasured cells were measured post hoc, outside the
  sealed inputs (D081); four remain unmeasured. The hand audit of the sampled
  false positives is still not done: D082 adds the review instrument, and a
  person still has to judge. `prereg-v3` is still absent from the remote:
  D083 makes the content-hash proof checkable without git and gives the owner
  a runbook, and the registration date remains uncheckable. The legacy
  seed-521 gate failure has a measured design for a fix outside `src/`
  (D084); it is not adopted and `src/` is unchanged. The question D068 left
  open has a pilot answer on one model family (D078). New and unfavourable:
  the registered H5 margin is matched by a positional guess that opens no
  scan (D086); the registered H5 reading is unchanged and the paper now says
  both.

Reversal clause: any lane can be withdrawn by its own reversal clause; its
number is then left unused, not reassigned. Withdrawing D079 returns the
Hugging Face index to schema `malha-hf/1` and reopens the failure D080 names.
If the integration is abandoned, the worker branches are unchanged and carry
their original numbering.

## D088 (wave-4 lane `overlay-agent-harness`) — POST HOC: a second episode on the D078 overlay pairs, with a same-world retest (2026-12-01)

D078 answered the question D068 left open with one episode per world and
said so in its limits: the agent's run-to-run variance sat inside every pair
difference, and nothing compared a world with itself. This entry adds the
second episode and the readings that need it. Post hoc, exploratory,
additive; not a registration, and decided after the D078 result was known.

- **What was added.** `scripts/v3_overlay_replicate.py`,
  `tests/test_v3_overlay_replicate.py`, a section in
  `docs/V3_OVERLAY_HARNESS.md`, the generated files under
  `results/v3_overlay/replicate/` (protocol, plan, shard rows, run journal,
  analysis, report), and the `overlay-replicate-*` Makefile targets.
- **What was not touched.** Nothing under `src/`, no taxonomy, contract,
  registration, registered pool, row, table or paper source. Every file D078
  wrote is byte-identical: its shards are read as the sealed episode-0 input,
  its script is imported and not edited, and a test holds that its analysis
  still rebuilds. The runner is `scripts/run_v2_ablation.py api`, unchanged.
- **How episode 1 is added without rerunning episode 0.** The replicate shard
  files start as byte copies of the D078 shards. The runner's resume key
  includes the episode index, so asked for two episodes it appends only
  episode 1. `run`, `analyze`, `status` and a test verify the prefix; `run`
  refuses when an eligible seed has no scored episode-0 row in it.
- **Readings fixed before any episode-1 row.**
  `results/v3_overlay/replicate/PROTOCOL.json` names the D078 protocol by
  hash and fixes: replication (D078's statistic, interval and verdict wording
  on episode 1 alone), retest (episode 1 minus episode 0 on the same world,
  per condition), pooled (both episodes), and stability (the pair difference
  of episode 1 minus that of episode 0). The protocol commit is recorded in
  every journal line and was pushed before the run started.
- **Same guard as D078.** Budget cap on everything in the shard files,
  copied rows included; probe; pool hash check against
  `POOL_MANIFEST.json`; both conditions of a block launched together; error
  rows retried, never imputed. Blocks were eight seeds wide here against
  four in D078; the protocol fixes the order, not the width.
- **Kept visible.** The retest reading is reported for both conditions with
  true positives and loss beside false positives. A shift between episodes,
  if the interval shows one, is stated as a shift and not explained away;
  the two episodes ran in different sessions, so it would mix agent variance
  with any provider change. Whatever the replication verdict is, D078's
  verdict stands as the episode-0 result and is not rewritten.
- **Not claimed.** Still one model family and one noise level. Not evidence
  for or against any registered hypothesis; no registered number is
  recomputed on overlay worlds; nothing here is cited in the paper. The
  overlay's description/treatment split still has no fiscal review. Numbers
  live in `results/v3_overlay/replicate/REPORT.md`, not here.

Reversal clause: delete the paths above, the Makefile targets, the section in
`docs/V3_OVERLAY_HARNESS.md` and this entry; D078 is unaffected. If a v3
generator is registered, these rows are superseded with D078's and labelled
as the exploratory run that preceded it.

## D089 (wave-4 lane `hf-determinism-fix`) — POST HOC: the Hugging Face folder is built with other gzip implementations and the D079 statement is measured, not only asserted (2026-12-01)

Post-freeze entry outside the frozen set. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. `scripts/build_release.py`,
`scripts/build_hf_artifacts.py`, `tests/test_hf_artifacts.py` and the committed
indexes under `release/` are not changed, so `hf-check` and the rebuild test
are exactly as D079 left them. No episode was run or rescored and no result
number changes. Nothing was uploaded, tagged, deposited or published. This is
an engineering measurement of the release packaging; it is not evidence about
any hypothesis.

- **Why.** The wave-3 verifier found the D079 blocker closed and listed, as
  still open, that archive equality across gzip implementations was
  unmeasured. D079 says so itself under Limits: the branch in which gzip
  writes other bytes was exercised only by changing the compression level of
  one zlib, on a small test repository. The statement that the folder is a
  function of the commit and of gzip's bytes, with the gzip-dependent files
  declared, had never met a second implementation or the real commit.
- **What was done.** `scripts/hf_cross_gzip.py measure` builds the folder from
  the commit the committed index names, once per compressor, by replacing
  only `build_release.gz_bytes`: the release call, another level of the
  standard library, and the other implementations the machine had (the
  `gzip` program, zlib-ng, ISA-L, and the release call under a second Python
  with another zlib). The two extra Python packages were installed into a
  scratch directory for the run and are not project dependencies; a machine
  without them measures the rest and lists them as not measured. For each
  build it records whether `verify` accepts the folder, whether every tar
  digest and the commit-invariant digest equal the reference build's, whether
  the `gzip` program decompresses every archive to its `tar_sha256`, which
  files differ, which fields of `RELEASE.json` differ, whether the text files
  that quote an archive differ in digits and digests only, and how
  `verify --index` names the difference from the reference build. The
  receipt is `results/release/hf_cross_gzip.json`; the generated note is
  `docs/HF_CROSS_GZIP.md`. Which compressors wrote other bytes, which wrote
  the reference's bytes, and every count are in those two files and are not
  repeated here.
- **What the measurement corrected.** The D079 test asserts that another gzip
  output changes exactly the declared files. That holds for another level.
  It is not the general rule: on the test repository zlib-ng wrote some
  archives with the reference's bytes and others not, so the files that
  differ are a subset of the declared list. The rule the receipt checks is
  the stricter correct one: no file outside the declared list differs; the
  declared files that quote an archive all differ exactly when an archive
  does; the archives counted as differing are the archives listed. The D079
  test is left as it is, because its level-1 case does change every archive.
- **Receipt semantics.** The receipt keeps apart what is a function of the
  commit (the invariant digest, the tar digests, the declared list) and what
  was observed on one machine (compressor versions, archive sizes and
  digests). Nothing observed is compared on another machine, which is the
  mistake D079 removed and this entry does not repeat. `make
  hf-cross-gzip-check`, and the test that runs it, re-derive every verdict
  from the recorded rows, require the note to be what the receipt renders to,
  require that at least one build wrote other archive bytes, and fail when
  `build_release.py`, `build_hf_artifacts.py` or the measuring script is no
  longer the file that was measured. They do not fail when the index is
  rebuilt from a later commit with the same builders: the property belongs to
  the builders, and the receipt names the commit it used. On every machine
  the test suite repeats the measurement on a small repository with whatever
  compressors are present.
- **Mutation tests** (`tests/test_hf_cross_gzip.py`). A gzip-dependent value
  written into `VERSIONS.json`, a file outside the declared list, yields a
  folder that `verify` accepts and a row that fails. A compressor that
  changes one byte of the stream, or stamps the gzip header, stops the build.
  Each recorded failure, set alone, fails the row and the check. A forged
  summary, a changed builder digest, a receipt in which no archive differs
  and a commit-determined value that differs between rows are each refused.
- **Limits.** One machine and the compressors it had. Steps that read only
  the commit (reading the tree and the gates) run once per process and are
  reused there; the builds may run in forked worker processes. Two zlib builds writing equal archives is an
  observation about those two builds. No claim is made about a compressor
  that was not run. The upload has still never been executed.

Reversal clause: delete `scripts/hf_cross_gzip.py`,
`tests/test_hf_cross_gzip.py`, `results/release/hf_cross_gzip.json`,
`docs/HF_CROSS_GZIP.md` and the two Makefile targets, and keep this entry; the
D079 limit then stands as written.

## D090 (wave-4 lane `full-green-ci`; entry written by the integration) — a second hosted job compiles the paper, each hosted job has its own committed receipt, and the full tier checks the paper preflight (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. The lane wrote no entry so that its
hosted receipts would stay about its own tree; this one records what it
changed. No number is repeated here; step counts and test counts are in the
receipts under `results/ci/`.

- **Second hosted job.** `.github/workflows/repro.yml` gains `fresh-clone-tex`
  on `ubuntu-22.04` with the distribution's TeX Live and poppler. It runs the
  `full` tier, so `make arxiv-check` is no longer verified on one machine
  only. The first job is unchanged (extended tier, no TeX).
- **The full tier checks the preflight.** `scripts/ci_validate.py` adds
  `paper_preflight_check` (`make paper-preflight-check`) to the `full` tier.
  D096 adds the same step; one copy is kept.
- **One committed receipt per hosted job.**
  `results/ci/github_actions_receipt.json` (extended) and
  `results/ci/github_actions_full_receipt.json` (full). `observe
  --fetch-receipt` stores each job's uploaded file byte for byte and refuses
  one that names another commit or a tier no job runs. `check --require-all`
  (`make ci-receipt-check-all`) also fails when the local receipt or a hosted
  one is absent; `make ci-fetch` fails unless the head is green and every
  job's receipt was stored.
- **Preflight wording.** `scripts/paper_preflight.py` prints passes, failures
  and observations as three counts. An observation gates nothing and is no
  longer counted as a check that holds.
- **Closing procedure.** `docs/CI-COVERAGE.md`, "Closing a branch head". A
  receipt is about the tracked tree without `results/ci/`, so any later
  commit that changes another file makes every committed receipt stale, and
  `check` says so.

What this does not show. The hosted TeX job passes only while the runner's
TeX packages are the ones that wrote the committed arXiv manifest and
preflight report; neither hosted job has `tectonic`. The receipts the lane
committed are about the lane's tree and are replaced at the integrated head;
whether that was done, and for which receipts, is in
`docs/W4_INTEGRATION_REPORT.md`. A defect the lane found and did not fix
stays: `dirty()` in `scripts/ci_validate.py` can misread the first line of
`git status --porcelain` and report an unstaged change under `results/ci/`
as a dirty tree. It errs toward a red receipt, never a green one.

Reversal clause: delete the `fresh-clone-tex` job, the
`paper_preflight_check` step, `ACTIONS_RECEIPTS`, the `ci-fetch` and
`ci-receipt-check-all` targets and the static-row test in
`tests/test_paper_preflight.py`; `results/ci/github_actions_full_receipt.json`
is then removed with them and D080 stands as it was.

## D091 (wave-4 lane `missing-cells-depth`) — POST HOC: three open cells advanced and none completed; guard gains a canary launch, an overshoot record and a journal check; frontier readings computed outside the lane (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited and no file under `results/v22/glm_agent_shards`,
`results/v22/frontier_shards` or `results/v22/vlm_ocr_shards` is written. No
registered point, interval, decision or status changes, and no table, macro or
sentence of the paper or the README cites the new rows. Numbers are not
repeated here; they are in the generated files named below.

- **What was drawn, with the credential already present in the environment**
  (never printed or written). Through `scripts/v22_missing_cells.py run
  --canary` with explicit caps, after `prepare` regenerated the confirmatory
  `mild_scan` and `noisy_scan` pools and every world matched its committed
  `POOL_MANIFEST.json` hash: transcripts for `vlm/v22/mild_scan`, and episodes
  of `agent/v22/noisy_scan/agent_v2_ledger+deepseek`. **No cell was
  completed.** The counts are in `docs/V22_MISSING_CELLS.md`; caps, charges,
  measured spend and exits are in `results/v22/missing_cells/run_journal.jsonl`
  (`scripts/v22_missing_cells.py journal`).
- **How each run ended, stated because it is unflattering.** The first
  transcript run stopped with exit 75 on one HTTP 429 whose body said the
  service was overloaded (the error row is in
  `results/v22/missing_cells/measured/vlm_ocr_shards/usage_confirmatory.jsonl`);
  the guard does not tell that from a closed usage window. The same command
  was started once more. That second run and the `deepseek` run were then
  stopped by the operator of this lane for wall-clock reasons, by terminating
  the runner child so that the guard wrote its `end` row (launch return code
  -15, outcomes `stalled` and `failed:-15`, exit 4). Episodes and requests in
  flight at that moment wrote no row. The provider may have served and counted
  them, so the journal's spend for those two runs is a lower bound. The
  `agent_v2_sql+deepseek` cell drew no row: its canary launch was terminated
  too.
- **Evidential status.** Post hoc and exploratory; incomplete cells draw no
  reading. No floor was scored from the partial `mild_scan` transcript cache
  (`scripts/run_vlm_ocr_floor.py eval` is all-or-nothing per arm and was not
  run). For the frontier lane,
  `scripts/build_v22_frontier_posthoc.py` executes the lane's own
  `results/v22/frontier_shards/analyze.py` unchanged except for where it reads
  the frontier rows and with its two output statements removed, and writes
  `results/v22/missing_cells/FRONTIER_POSTHOC.json` and
  `docs/V22_MISSING_CELLS_FRONTIER.md`. Under the completeness rule of the
  lane's `SPEC.md` every frontier contrast there is marked incomplete and
  draws nothing. The `ledger+deepseek` rows now come from two sessions on
  different dates.
- **Guard changes** (`scripts/v22_missing_cells.py`; tests in
  `tests/test_v22_missing_cells.py` and `tests/test_v22_missing_cells_e2e.py`,
  no model call in any test): (a) `--canary` launches a cell one unit at a
  time until the invocation has measured one successful unit of it, so the
  launch charged from the reference alone is one unit, not one batch; (b) the
  `end` row records measured spend beyond each cap; (c) `journal` summarises
  the journal per invocation and `journal --check` exits 1 on a run without an
  `end` row or beyond a cap; (d) the cloud wrapper is run end to end as real
  processes against stand-in runners: completion, exit 75 and resume, exit 5
  under a token cap and resume, a guard killed mid-line, and refusal without a
  credential, with a sentinel key that must appear in no output or file.
- **Known gaps left open.** A launch terminated from outside is journalled
  with zero measured spend even if requests completed; an overloaded-service
  429 is treated as a closed window; there is no graceful stop other than the
  caps. The legacy-pool hybrid cell stays blocked (no committed manifest).
- **Not done.** The new rows are not merged into any sealed file, not added to
  the Hugging Face or arXiv packages, and not cited in the paper.

Reversal clause: delete
`results/v22/missing_cells/measured/frontier_shards/`,
`results/v22/missing_cells/measured/vlm_ocr_shards/cache/confirmatory/`,
`results/v22/missing_cells/measured/vlm_ocr_shards/usage_confirmatory.jsonl`,
`results/v22/missing_cells/FRONTIER_POSTHOC.json`,
`docs/V22_MISSING_CELLS_FRONTIER.md`, the builder and its test, and rerun
`scripts/v22_missing_cells.py plan` and
`scripts/build_v22_missing_cells_measured.py`; the ledger then shows the cells
as D081 left them. The journal rows of these runs stay, as a record that the
calls were made. The guard changes can be withdrawn separately by reverting
`scripts/v22_missing_cells.py` to its D081 state; `--canary` is off by
default. A later session that completes these cells must say that their rows
span sessions.

## D092 (wave-4 lane `fp-audit-instrument`) — POST HOC: the review instrument gets a committed record of a complete live image check, a check of the reading packet, and a measurement of how blind the blind sheet is; still no human verdict (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. The D064 population, sample, sheets, key, report and tables, the D071
evidence and the D082 readiness files, checklists and practice set are
byte-identical to before. No episode was run or rescored and no reported
number changes. Numbers are not repeated here; each bullet names the artifact
that holds them.

- **What was open.** D082 left two things. (a) The comparison of the scan
  images of a regenerated pool with the hashes in the evidence had only been
  run on an incomplete pool, and its outcome was a sentence in a lane report,
  not a file. (b) `docs/FP_AUDIT.md` says blinding is partial because the
  claim is shown verbatim; nothing said how partial, and the only blinding
  check was a search for arm names in the claim text.
- **Live check, as a record.** `scripts/fp_review.py readiness --pool
  <scratch> --receipt` regenerates or rehashes every world the sample and the
  practice set need, stops unless each world hash equals the committed pool
  manifest, compares every scan image the evidence names with the world's
  file, and writes `results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.json`
  and `.md`. With `--packet <dir>` it also checks the HTML reading packet of
  `build_v22_fp_evidence.py --packet`: a page per item, every image present
  with the recorded hash, no key, population or truth file, no arm or model
  name on a page. The record holds counts, hashes of the image list and of the
  evidence file, and the Tesseract and Python versions; it holds no path and
  no date. Offline, `readiness` (with or without `--check`) fails if the
  record is missing, did not pass, is incomplete, or is about evidence other
  than the committed one. It cannot re-observe the images without a pool.
- **Blinding, measured by a program.** `scripts/fp_blinding_audit.py` joins
  the blind sheet with `sheets/key.csv` and asks how well two things can be
  guessed from the columns a reviewer sees: whether a finding was handed over
  by the deterministic pre-pass or originated with the model, and which arm
  produced it. Output: `results/v22/fp_audit/blinding/BLINDING_AUDIT.json`
  and `.md`. `fp_review.py` still never opens the key; a test checks that it
  does not import the new script.
- **Fixed by this entry, before any verdict or guess exists.** The guesser
  (Bernoulli naive Bayes, add-one smoothing); the four nested column sets
  (pool and noise; plus claimed class; plus the form of the claim; plus its
  words); the scoring (every item guessed by a model fitted without any item
  of its world, at any noise level); the baseline (most common class of the
  training fold); the statistic (balanced accuracy); the permutation count
  and seed, and the second permutation scheme within pool and noise; the
  feature threshold and length bins. All are constants at the top of the
  script. The reviewer question and its three answers (rule pre-pass, model,
  cannot tell), that it is asked only after a signed attestation, and the
  index computed from it (Bang's, per true origin).
- **Blinding, asked of the reviewer.** `fp_blinding_audit.py guess --auditor
  <id>` asks a reviewer, after the last verdict and the signed attestation,
  which origin they believe each judged claim had, and writes
  `blinding/<id>.origin_guess.csv`. The report scores the guesses against the
  key. It needs a terminal and refuses an auditor id that names a model.
  Nobody has guessed; the report says `not_done`.
- **What the program found.** In `BLINDING_AUDIT.md`. The origin table is not
  at the level of always answering the most common class; the reader should
  take the sheet as not blind to origin. The arm table is nearer the
  baseline, and part of what is there is already given by pool and noise
  level, which the sheet must show.
- **What follows for the audit, and what does not.** A verdict that differs
  by origin cannot be read as free of the reviewer's expectation about
  rule-made and model-made claims. The D064 estimate is by cell and code and
  is unchanged; no weight, stratum or item changes. Nothing here says that a
  reviewer will notice what a classifier does, or that noticing moves a
  verdict; that needs verdicts and the reviewers' own guesses.
- **Not written.** The report gives accuracies per column set. It names no
  token, no cue, no per-item guess and no per-item label, so it does not
  teach a reviewer to tell the origins apart; a test checks the files for
  item ids, verdict codes and feature names. Naming which column set suffices
  is the least that states the finding.
- **What this is not.** No verdict was entered, by a person or a program;
  `verdicts/`, `reconciliation/` and `blinding/` hold no reviewer file,
  `fp_audit.json` says `not_done`. The guess sheets and scripted answers in
  `tests/test_v22_fp_blinding.py` are fixtures in temporary directories with
  answers chosen by position. The live record is one run on one machine.
- **Limits.** The guesser is one simple model; a stronger one could do
  better, so its accuracy is a floor on what the sheet gives away. The items
  are the stratified sample, unweighted. The permutation p-value cannot be
  smaller than one over the permutation count plus one. The packet check
  looks for names and files, not for subtler leaks.

Reversal clause: delete `scripts/fp_blinding_audit.py`,
`results/v22/fp_audit/blinding/`, `instrument/LIVE_IMAGE_CHECK.{json,md}`,
`tests/test_v22_fp_blinding.py`, the receipt and packet functions and flags
of `scripts/fp_review.py` with their tests, the line in
`scripts/rebuild_v22.sh`, the Makefile target and the paragraphs added to
`docs/FP_AUDIT.md`, `docs/FP_AUDIT_INSTRUMENT.md` and
`docs/FP_AUDIT_REVIEWER.md`; D064, D071 and D082 are then as they were. If
the guesser, a column set or the permutation scheme must change after this
entry, the old report is kept beside the new one and both are reported. If a
reviewer has guessed and the question must change, the recorded guesses stay
and are reported with the question they answered. If the evidence is rebuilt,
the live record is stale by its own check and must be re-observed on a
complete pool before a reviewer starts.

## D093 (wave-4 lane `preregv3-provenance`) — POST HOC: the recorded `prereg-v3` objects are committed and verified, the hosting service's clock is read as an upper bound, and the wording gate reads sentence pairs; nothing was tagged and the registration is still not dated (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, no date was set by hand, and nothing was sent to a
timestamping service, a deposit or a venue.** Counts and times are in the
generated files named below, not here.

- **What D083 left open.** D083 gave the record a proof at the level
  `content_hash_only` and said that the recorded tag and commit objects were
  held by nobody but the owner. Three things were open: whether those objects
  still existed anywhere, whether any clock other than the authors' had seen
  the registration text, and the gate's stated blind spot (the registration
  named in one sentence and dated in the next).
- **The objects existed, and are now in the tree.** The development checkout
  on the machine the v2.2 measurements were run from still held
  `refs/tags/prereg-v3`, and its object is the recorded one. `export` (D083,
  runbook case A1) read the tag object, the commit object and the tree
  objects on the paths to the registration, the contrasts and the designs
  into `results/provenance/prereg_v3_objects.json`. It reads with
  `rev-parse` and `cat-file` and writes nothing into that checkout.
  `verify --write` then recomputed every identifier from the bundle with the
  standard library: the level in `results/provenance/prereg_v3_proof.json` is
  `recorded_objects_verified`, with every object check passing. What that
  shows: the recorded tag and commit identifiers are hashes over this
  registration text, these contrasts, these designs, the recorded parent and
  the recorded times, and the committed content of the recorded commit has no
  pool directory and no episode file. The bundle holds no file content.
- **Why this lane committed it and did not leave it to the owner.** D083 made
  the step the owner's because the bundle discloses the author line of the
  recorded commit and the file names of its top directories. Both were
  compared with the public branch before the commit: the author line is the
  hosting service's no-reply address, which is already the author line of
  commits on the public remote, and every name in the bundle is a path
  component of the tracked tree. `tests/test_prereg_v3_proof.py` keeps the
  second comparison, the shape of the address and the absence of any blob or
  signature as tests. The tag object's message is the authors' sentence that
  the text was frozen before the pools; it sits inside the bundle as part of
  what is hashed and is not a finding of the proof.
- **What the bundle does not do.** It is not a date. The times in the objects
  were written by the authors' machine, and a commit says nothing about a
  working directory. `not_shown` in the proof file still lists when the
  registration was written, whether it preceded any world or run, and what was
  in the working directory outside the commit; the generated paper sentence
  (`\prvThreeEvidence`) says the times are not an independent date. The ref
  `prereg-v3` is still absent from every clone and from the remote, and the
  tag audit (`results/provenance/tag_audit.json`) is unchanged.
- **The one clock that is not the authors'.**
  `scripts/prereg_v3_remote_anchor.py observe` reads the hosting service's
  log of ref creations and pushes and writes to
  `results/provenance/prereg_v3_remote_anchor.json` the first entry whose
  commit holds the registration text as the recorded blob, together with the
  refs that are older in the log and whether their histories hold the file
  (none does). That entry is an upper bound on when the text existed. It is
  later than the recorded tagger time, so it cannot confirm that time, and
  the commit it names also holds the pool manifests and the result shards.
  **This is a negative result for ordering and is reported as one:** no
  third-party clock places the registration ahead of any measurement, and
  none can now be made to. The paper carries the generated sentence
  `\prvAnchorThree` after `\prvThreeEvidence`. `check` (offline, in
  `make provenance-gate`) re-derives from the clone the blob at that commit,
  the measurement files in it and the absence of the registration from the
  older refs; the service's timestamps can only be re-read from the service.
- **Wording gate.** A sentence that dates something without attribution,
  directly after a sentence that names the v3 registration, is now refused;
  an attribution in either sentence clears it. The two release READMEs
  (`release/hf-v2.2/README.md`, `release/v22-exploratory/README.md`) are added
  to the files read. No existing sentence had to change for either rule.
- **A defect found in D083's tool.** `export` crashed on a `python3` older
  than 3.11 (`datetime.UTC`) before printing any check, and the runbook names
  `python3` for that command. Fixed; a test holds it.
- **Limits.** The bundle was read from a checkout on a shared machine, not
  handed over by the owner; what vouches for it is that it hashes to the
  identifiers that were already committed in the sealed record, not where it
  came from. Git identifiers are SHA-1. The anchor is the service's log as
  returned on the observation date to a token with read access; a ref the
  service no longer lists, or a copy of the text in another repository, is not
  covered, and a reader without access cannot re-read it. The pair rule looks
  one sentence back; a date two sentences away, or worded outside the listed
  shapes, still passes. The paper changed by one generated sentence and one
  reworded sentence, so the PDFs, the arXiv package manifest and the preflight
  report were regenerated; the release and Hugging Face indexes were not
  rebuilt by this lane.

Reversal clause: to withdraw the bundle, delete
`results/provenance/prereg_v3_objects.json` and run
`scripts/prereg_v3_proof.py verify --write`; the level returns to
`content_hash_only` (a test holds that this is a pass, not a failure) and the
paper sentence changes with it. To withdraw the anchor, delete
`scripts/prereg_v3_remote_anchor.py`, its test, the anchor file, its macro
file, the `Makefile` line and the `\input` and `\prvAnchorThree` in the paper.
To withdraw the pair rule, remove the branch marked D093 in
`wording_problems`. Keep this entry in every case. If the owner pushes the
original tag object or adds a signed attestation (runbook cases A2 and B),
report it as new, in a new entry; neither turns the bundle or the anchor into
a date.

## D094 (wave-4 lane `seed521-v3-design`) — POST HOC: every class's injector targets are swept against the frozen gate; the ledger and no-op changes D084 named are prototyped outside `src/`; none is adopted (2026-12-01)

Post-freeze entry, design only, continuing D084. No frozen file is edited:
nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No gate file is rewritten, no
episode was run or rescored and no reported number changes. Every reading
below is a field of `results/v3_design/coverage_sweep.json`, written by
`scripts/v3_coverage_design.py build`; the artifact is cited instead of the
value. The note is `docs/V3_COVERAGE_DESIGN.md`. If the integration renumbers
this entry, the lane number is the one in the worker branch.

D084 found one class whose injector can pick a target the frozen oracle does
not read, asked a later registration to state target coverage for every
class, and left three items "named, not prototyped". This entry measures the
first and prototypes two of the three.

- **Target-coverage sweep.** Each implemented class's frozen injector is run
  alone on defect-free scratch worlds with the first target draw of its
  stream forced to each candidate in turn (a capped, evenly spaced subset
  when the list is long; several streams when the injector draws no target),
  and the frozen gate is asked whether the defect is recovered
  (`target_coverage_sweep.method`). On the targets tried, the only class with
  a miss is `j100_vs_i155_break`, on aggregate rows, and frozen plus D084's
  `INV-J100-AGG` recovers them
  (`classes_with_a_target_the_frozen_gate_misses`,
  `classes_still_missed_with_inv_j100_agg`). No injection changed nothing the
  gate reads and no injector refused a forced target
  (`classes_with_an_injection_that_changed_nothing`,
  `classes_whose_injector_refused_a_target`). This is a sample: one forced
  draw, one defect per world, `overt`, `clean`, few worlds for the scan
  classes. It does not show that no other blind spot exists.
- **Recorded on the way: cross-class citations.** Injected alone, three
  classes make the frozen engine emit a finding mapped to a class the world
  does not contain
  (`classes_whose_injection_makes_the_engine_cite_another_class`,
  `by_class.*.classes_cited_without_being_injected`). The `unrecorded_nfe`
  numbering hole was known (D068 C5, D078); the two between
  `nfe_value_mismatch` and `unbalanced_entry` were not recorded before. The
  gate is unaffected. How the frozen scorer prices such a finding for an
  engine arm was not examined and no arm was run; no reported floor is
  restated.
- **Also recorded: the gate has two paths.** For the eight classes recovered
  through `oracle_check` / `oracle_check_scan` the gate reads the injected
  defect's own parameters, so a pass confirms presence in the artifacts, not
  that a rule finds it unprompted (`method.gate_path_by_class`). This is how
  the gate is specified, not a new fault; it limits what the sweep can say
  about those classes.
- **Proposed ledger aggregates.** An aggregate J100 row adds the
  debit-positive balances below it and states the sum in its own nature. With
  it swapped in memory, the books and defect lists of the 2.2 worlds rebuilt
  here do not change
  (`ledger_debit_positive_aggregates.no_world_changes`, per pool in
  `books_under_proposed_ledger_vs_frozen`), and D084's contra-account entry
  no longer makes `INV-J100-AGG` fire (`contra_account_counterfactual`).
  `j150_rows` is not prototyped.
- **Proposed no-op guard.** The J100 break's candidate list excludes rows the
  0.91 scaling would not move. The scratch range holds no such row
  (`j100_noop_guard.candidate_rows_the_break_would_not_move`), so on
  generated worlds the guard is shown only to change nothing
  (`same_stream_same_pick`); a test plants a row to exercise it.
- **No new seed is spent.** Only 8001–8060, already spent by D084
  (`inputs.new_seeds_spent`).
- **Status of seeds 601–660 and of every reported result: unchanged.**

Not done, and not claimed:

- The fix. `src/` is as it was; `make validate` gates the frozen oracle.
- Any arm, floor or agent run; any scoring.
- `mild_scan`, `noisy_scan`, the `subtle` profile, multi-defect worlds.
- `j150_rows` and a J150 rule.

Tests: `tests/test_v3_coverage_design.py`. `make coverage-design-check`
rebuilds the artifact and fails on drift (minutes).

Reversal clause: if a clone does not rebuild the artifact (`build --check`),
the readings are withdrawn for that clone's platform. If a target the sweep
tried is later shown to be missed by the frozen gate, or the proposed ledger
is shown to change a 2.2 world's books, the corresponding reading is
withdrawn by a dated entry. Removing the script, the test, the note, the
artifact and the two Makefile targets restores the previous state; no
registered artifact depends on them.

## D095 (wave-4 lane `hf-release-execute`) — the Hugging Face publish is one command on top of the D079 gate; a freshness check for the committed indexes; nothing was uploaded (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; counts,
sizes and digests are in the generated files under `release/`. Nothing was
tagged, deposited, submitted or opened as a pull request, and **nothing was
uploaded**: this machine holds no Hugging Face credential.

Context. D087 did not merge the wave-3 lane of this name because it was
written against the `malha-hf/1` folder and offered `--accept-machine-bytes`,
which rewrote the committed index. The wave-3 verifier found the committed
paper preflight older than the indexes it quotes, with no check that says so.
This entry ports the parts D087 named as worth keeping onto the D079 folder
and decides how strict the publish gate is.

- **The publish gate is D079's, unrelaxed.** `make hf-publish`
  (`scripts/build_hf_artifacts.py publish`) rebuilds the folder from the
  commit the committed index names, with that commit's own builder in a
  detached worktree, and requires the result to equal `release/hf-v2.2/`
  byte for byte. A machine whose gzip writes other archive bytes is told
  that the commit-invariant digest agrees and the archive bytes do not, and
  stops. No option rewrites a committed file; `--accept-machine-bytes` does
  not exist. The way out on such a machine is `make release-refresh`, a
  commit, and a rerun.
- **One command.** After the comparison, `publish` reads the dataset
  repository (public API, no token) and the source repository
  (`git ls-remote`, no token), runs each planned command through the pinned
  CLI against an endpoint where nothing listens, and writes
  `UPLOAD_PLAN.md`, `UPLOAD_PLAN.json` and `REMOTE_STATE.json`. Without a
  credential it exits 3 there. With one it runs the plan and writes
  `UPLOAD_RECEIPT.json` from what the remote says afterwards. A rerun
  continues from the state the remote is in (`not_started`,
  `uploaded_untagged`, `complete`, `blocked`).
- **Two defects of the D076 plan, fixed.** The round trip compared the
  download with the `SHA256SUMS` it had just downloaded; it now compares that
  file with the local one first. A source commit that no branch or tag of the
  public source repository reaches is a blocker, because the card links to it.
- **Freshness.** `make hf-fresh` says whether each committed index describes
  HEAD. An index cannot name its own commit, so paths written from an index
  do not count: `release/`, and the paper preflight report and its rendering
  (`paper/arxiv/PREFLIGHT.json`, `docs/PAPER_PREFLIGHT.md`), which quote the
  index's commit. The same command checks, without TeX, that the committed
  preflight quotes the commit of each committed index and lists the paper
  files git lists. At the wave-3 head it reported both indexes stale by one
  path and the preflight stale for both, which is the verifier's finding.
  It is not part of `make validate`: a branch that changes any file would
  fail until its indexes are rebuilt. The test suite holds the weaker
  property that an index names a commit HEAD descends from.
- **Indexes rebuilt.** `release/v22-exploratory/` and `release/hf-v2.2/` are
  rebuilt from the commit that carries this entry (`make release-refresh`),
  the preflight is regenerated after them, and `make hf-publish` was run on
  this machine. What it observed is in `release/hf-v2.2/UPLOAD_PLAN.json`
  (`remote_state`, `blockers`, `github`, `cli_check`, `credentials`).

What this does not show. No command of the plan was accepted by the real
hub: the syntax check proves the pinned CLI parses the arguments and nothing
else, and the execution tests run against a directory that plays the hub.
The first real run may fail on a permission, a size limit or a server-side
rule. Archive equality across gzip implementations is still unmeasured; the
gate refuses such a machine rather than assume it. The GitHub release that
`release/v22-exploratory/README.md` describes was not created and has no
executor. The bundles of an index hold the preflight report of the commit
before it, which quotes the previous index; that regress is not removable.

Reversal clause: remove the `fresh` and `publish` subcommands, the
`hf-fresh`, `release-refresh` and `hf-publish` targets and their tests, and
return `plan` to schema `malha-hf-upload-plan/1`; the folder, its manifest
schema (`malha-hf/2`) and D079 are unaffected. If the first real upload
shows a planned command to be wrong, the plan is corrected in a new entry and
the receipt of the failed run is kept.

## D096 (wave-4 lane `paper-final-read`) — paper preflight: the report is regenerated and gated, and the macro check covers every macro file the source reads (2026-12-01)

A second final read of `paper/malha.tex` and `paper/malha.pdf` at the wave-3
integrated head, as the D085 program plus a look at every rendered page.
Nothing was submitted, uploaded, deposited or tagged. No result, interval,
decision, status or sentence about a result changed. No file under `src/`,
`taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*` or the
sealed result inputs was touched, and `paper/malha.tex` was not edited. The
generated files that changed are listed below; under `results/` the one
changed file is `results/provenance/tag_statement.json`, which records the
last entry of this log.

- **What the wave-3 verifier found, and what closes it.** At the wave-3 head
  `make paper-preflight-check` failed: `paper/arxiv/PREFLIGHT.json` and
  `docs/PAPER_PREFLIGHT.md` had been written before the release indexes were
  rebuilt, and their release-index row still listed paper files as changed.
  No tier of `scripts/ci_validate.py` ran the check and
  `tests/test_paper_preflight.py` compared only three hashes. Now (a) a test
  that needs no TeX fails when any static row of the committed report differs
  from what a static run writes, so `make validate` sees this kind of
  staleness; (b) `make paper-preflight-check` is a step of the `full` tier,
  after `arxiv-check`; (c) the two outputs are regenerated.
- **A gap in the D085 check itself.** The script kept a list of three macro
  files and looked for three macro prefixes. D083 and D086 each added a macro
  file the source reads (`tables/prereg_v3_proof_macros.tex`,
  `tables/v22_positional_macros.tex`) with prefixes outside that list, so
  "every generated macro the source uses is defined in a generated file" was
  not looking at those macros at all. The macro files are now taken from the
  `\input{tables/..._macros}` lines of the source; the script fails if a
  `*_macros.tex` file exists that the source does not read, if a macro file
  does not name an existing generator in its first line, or if a generated
  macro has a prefix the script does not search for. With the two files
  covered the check holds; the counts are in the report. Whether a macro file
  is what its generator writes now is not checked here: `make repro-v22` and
  `make provenance-gate` do that.
- **Wording of the summary line.** The script printed "N of N checks hold",
  counting observations as checks that hold; the verifier noted the count was
  quoted that way. It now prints passes, failures and observations
  separately, as the generated document already did.
- **The pages.** Every page of the committed PDF was rendered and looked at.
  No PENDING box, no text outside the margins, no clipped table, no float
  separated from its caption. Left as they are and already reported by the
  program: negative numbers set with a hyphen in several generated tables
  (D085 gives the reason they are not changed), loose lines, and float pages
  with white space around a single float. Legibility of the smallest table
  type was judged by eye at screen resolution only.
- **Regenerated.** `paper/tables/provenance_macros.tex` and
  `results/provenance/tag_statement.json` (the decision range now ends at
  this entry), `paper/malha.pdf` and `paper/malha_v22_draft.pdf`,
  `paper/arxiv/MANIFEST.json`, `paper/arxiv/PREFLIGHT.json`,
  `docs/PAPER_PREFLIGHT.md`.
- **Limits.** The release index and the Hugging Face index name the commit
  they were built from; whether they were rebuilt after this entry is what
  the release-index row of the report says, and it is the report, not this
  entry, that is current. Compilation on arXiv's TeX Live was not run. The
  hosted workflow has no TeX, so the new step runs only where the `full`
  tier is run. The abstract is still longer than arXiv's abstract field; the
  choice of text for that field is still the authors'.

Reversal clause: revert the changes to `scripts/paper_preflight.py`,
`scripts/ci_validate.py` and `tests/test_paper_preflight.py`, regenerate the
files listed above, and remove this entry's two sentences from
`docs/CI-COVERAGE.md` and `docs/REPRODUCTION.md`. No result depends on any of
it.

## D097 (wave-4 lane `adversarial-v22`) — POST HOC: the substantive term prices the document value as the tax; the registered contrasts are repriced with the principal as a tax (2026-12-01)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`, and no
sealed result input. No episode was run, rerun, dropped or rescored; no
registered point, interval or decision changes. Numbers are not repeated here;
they are in `results/v22/posthoc_tax_base/tax_base_sensitivity.json` and its
generated `SUMMARY.md`.

- **The hole.** `src/malha/eval/loss.py::defect_exposure` prices a missed
  defect of a `substantive` class at `P_aut x (1 + 0.75) x vl_doc`, and adds
  the same term to the art. 12 piece for the `operation_plus_autuacao` classes.
  The document value stands as the principal. The frozen contract's row for
  these classes names evaded tax and has no principal term
  (`autuacao_principal`, `CONTRACTS.md`, fine table), the 75% fine is charged
  on the tax not paid (Lei 9.430/1996, art. 44, I), and no federal rate reaches
  the full value of a document. The implementation and the contract differ, no
  earlier entry records it, and the paper described the loss as priced from
  the statute. Every scan class is priced through this term, and the scan
  classes carry the v2.2 contrasts, so the price ratio of a miss to a false
  positive in those contrasts is a multiple of any statutory reading of it.
- **What was done.** `scripts/posthoc_tax_base.py`, outside `src/`, restates
  the frozen formula with one multiplier on the `P_aut` term and asserts that
  at multiplier one it equals the frozen function on every defect of every
  committed row and reproduces each registered point and interval. The frozen
  module is imported and not patched. Which findings match is decided by the
  registered scoring path; statistics are the registered ones. The readings
  take the principal as a statutory rate on the document value (PIS and
  COFINS, IRPJ with surcharge and CSLL, or their sum as a ceiling), priced as
  tax and fine or as the fine alone, which is the contract row without SELIC.
  The rates are the only typed figures, each with its article. No world is
  read; `--check` compares the committed outputs with a fresh build.
- **What it found (directions only).** (a) The two transcription readings, H2
  and H4, keep their registered readings under every repricing, and H3 stays
  unresolved. (b) The H1 mean, which favours the hybrid as registered, changes
  sign inside the range of the rates; at the lowest rate the floor is ahead
  with the interval excluding zero, and under no repricing is the hybrid
  ahead. (c) H5 keeps its registered reading at the two higher rates and is
  not resolved at the lowest. (d) The repriced term holds roughly half of the
  injected exposure on the regenerated pool and most of it on the subtle
  slice.
- **What it means.** The art. 12 amounts in the loss are the statute. The term
  that prices the scan classes is a declared parameter set above any statutory
  reading of it, and the two registered contrasts in which an agent arm is
  ahead on the mean are the two that depend on it. This agrees with, and
  narrows, what the paper already concludes: what holds is about reading the
  page.
- **Limits.** Post hoc: the readings were chosen after the registered results
  were seen. The multiplier acts on the same term as `P_aut`, so a lower base
  and a lower enforcement probability cannot be told apart; the registered
  conservative profile is the neutral profile at a multiplier of one third,
  and only the readings below that are outside the registered grid. Each rate
  is applied to every repriced class; which tax a class evades, and on what
  base, is a legal judgment not made here and not reviewed by a tax
  professional. SELIC is not priced. The false-positive price is held at its
  registered value. The art. 12 pieces are untouched: the presentation fine is
  charged per missed defect and the 1% cap per defect, not per filing period;
  the artifact counts the worlds where that could matter and does not reprice
  them. Only the five registered primary contrasts of v2.2 are repriced; the
  v1, v2 and v2.1 tables use the same term and were not.
- **Consequence for a later registration (adds to D056 (c)).** Before any
  world of a new range is generated: fix, per class, the tax evaded and its
  base, price the substantive term on that tax, state whether the principal is
  part of the loss, and register the document-value pricing only as a labelled
  sensitivity. `src/` and `CONTRACTS.md` stay as they are until then.
- **Where it is carried.** `paper/malha.tex` (abstract, the loss-model
  paragraph, one paragraph and Table `tab:v22taxbase` in the v2.2 section, the
  pricing limitation, the conclusion), through generated macros
  `paper/tables/v22_tax_base_macros.tex`; `docs/HANDOFF.md`, `README.md` and
  `docs/RED-TEAM.md` point to the artifact without figures.
  `scripts/rebuild_v22.sh` runs the builder; `tests/test_posthoc_tax_base.py`
  checks the multiplier-one identity, the unchanged registered readings, the
  inputs, the directions the prose states and the macros.

Reversal clause: delete `scripts/posthoc_tax_base.py`,
`results/v22/posthoc_tax_base/`, the two generated files under `paper/tables/`,
the test, the rebuild line and the paper passages that use `\vtb` macros. If a
tax professional's per-class reading of the principal is later registered, this
entry stays as a record of the scalar repricing and is superseded for anything
that reading covers.

## D098 — wave-4 integration: ten lanes merged, entries renumbered (2026-12-01)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. The integration ran no episode and rescored none;
no registered point, interval, decision or status changes. Numbers are not
repeated here. Nothing was tagged, uploaded, deposited, submitted or opened as
a pull request. What was validated on the integrated tree, and what was not,
is in `docs/W4_INTEGRATION_REPORT.md` and in the receipts under `results/ci/`.

- **What was merged.** As merge commits on `hillclimb/w4-integrated-malha`,
  each from the wave-3 head (`556a5f23`): `overlay-agent-harness`,
  `hf-determinism-fix`, `full-green-ci`, `missing-cells-depth`,
  `fp-audit-instrument`, `preregv3-provenance`, `seed521-v3-design`,
  `hf-release-execute`, `paper-final-read`, `adversarial-v22`. None was left
  out.
- **Renumbering.** Nine lanes appended an entry numbered D088 and one
  (`full-green-ci`) wrote none. None edited an earlier entry. By the D067
  rule they are numbered in merge order: D088 overlay-agent-harness
  (unchanged), D089 hf-determinism-fix, D090 full-green-ci (entry written
  here), D091 missing-cells-depth, D092 fp-audit-instrument, D093
  preregv3-provenance, D094 seed521-v3-design, D095 hf-release-execute, D096
  paper-final-read, D097 adversarial-v22. The overlay lane keeps D088 because
  its protocol file carries the number and was committed before its
  episode-1 rows; its run journal names that commit, so its bytes are left
  alone. For each other lane the number was changed in the files that lane
  added or changed, in one commit on top of the lane head before the merge.
  That includes the `decision` label of three generated records
  (`results/v22/fp_audit/blinding/BLINDING_AUDIT.json`,
  `results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.json`,
  `results/v3_design/coverage_sweep.json`); the label is the only byte
  changed in them and no measured value moved. The receipts under
  `results/ci/` carry no decision number and were not edited.
- **Conflicts.** `docs/DECISIONS.md` (appends, kept in merge order).
  `Makefile` (targets of eight lanes combined; `validate` keeps every gate).
  `scripts/paper_preflight.py`, `scripts/ci_validate.py` and
  `tests/test_paper_preflight.py` were changed by both D090 and D096 for the
  same finding: one `paper_preflight_check` step is kept, the three-count
  summary is D090's `tally`, the macro check is D096's, and of the two tests
  that compare the committed report's static rows with the tree the D096 one
  is kept, because on a shallow clone it leaves out one row where the other
  skipped the whole test. `paper/malha.tex` merged without conflict from D093
  and D097. Generated files that several lanes rebuilt were regenerated at
  the integrated head, not taken from a lane.
- **Wiring between lanes.** The D096 macro check fails on a generated macro
  whose prefix the script does not search for. D097 adds
  `paper/tables/v22_tax_base_macros.tex` with a prefix D096 did not know, so
  the prefix was added to the list; the check was not relaxed. The D089
  cross-gzip receipt names the hashes of three scripts, and D095 changes one
  of them (`scripts/build_hf_artifacts.py`), so the measurement was rerun on
  the integrated tree and the receipt and its note replaced; what was and
  was not measured in that rerun is in `results/release/hf_cross_gzip.json`.
- **Two closures that cannot both hold at one commit.** A CI receipt (D080,
  D090) is about the tracked tree without `results/ci/`. A release index
  (D074, D079, D095) names the commit it was built from, and `make hf-fresh`
  counts every path outside `release/` and the preflight report that changed
  since. An index rebuilt after the receipts makes the receipts stale; the
  receipts committed after the index make `make hf-fresh` report the index
  stale by the paths under `results/ci/`. The D089 receipt is the same kind
  of file: its test requires that it was measured at the commit the
  committed index names, so it is written after the index and counts
  against it. The indexes are built first, the cross-gzip receipt is
  measured from the index's commit next, and the CI receipts are committed
  last. `make hf-fresh` was not changed to overlook either: the bundles an
  index describes do lack those files as committed here (they carry the
  cross-gzip receipt measured one step earlier, on the same builder).
  `make hf-publish` therefore stops at this head unless it is told
  `--allow-stale`, which publishes the commit the index names.
- **Regenerated at the integrated head.** The decision-range macro and tag
  statement (D073), the prereg-v3 proof files (D083, D093), the PDFs, the
  arXiv manifest (D075), the paper preflight (D085, D096), the cross-gzip
  receipt (D089), the release index (D074) and the Hugging Face index under
  schema `malha-hf/2` (D079, D095) with its plan.
- **Wave-3 verifier residuals** (the not-blocking list of the verifier's
  report on `hillclimb/w3-integrated-malha`) and where they stand. (1) The
  stale paper preflight: regenerated, and gated without TeX in `make
  validate` and with TeX in the full tier (D090, D096). (2) `make
  ci-receipt-check`: the lane's procedure exists (D090); whether it was
  completed at this head is in the integration report, not here. (3)
  `docs/CI-COVERAGE.md` rewritten (D090). (4) The preflight summary no
  longer counts observations as checks that hold (D090, D096). (5) A hosted
  job now compiles the paper (D090); the hosted frozen base is still the
  default snapshot. (6) Still open: no human verdict in the hand audit
  (D092 measures the instrument and finds its sheet not blind to origin);
  no unmeasured cell was completed (D091 advanced three); `prereg-v3` is
  still absent from the remote and still not dated by a clock other than
  the authors', with an upper bound from the hosting service that orders
  nothing before measurement (D093); the seed-521 design is still not
  adopted (D094); the Hugging Face upload was still never executed (D095);
  cross-gzip archive equality is now measured on one machine (D089). (7)
  Provider rows of D078, D081, D088 and D091 still cannot be reproduced
  without credentials. New and unfavourable: under a statutory reading of
  the substantive term the registered H1 mean changes sign and H5 is not
  resolved at the lowest rate (D097); the registered readings are unchanged
  and the paper says both.

Reversal clause: any lane can be withdrawn by its own reversal clause; its
number is then left unused, not reassigned. Withdrawing D095 returns the
upload plan to schema `malha-hf-upload-plan/1` and makes the D089 receipt
stale until it is rerun. If the integration is abandoned, the worker
branches are unchanged and carry their original numbering.

## D099 (wave-5 lane `seed521-overlay-implementation`) — POST HOC: the D084/D094 design is composed into one exploratory generation path outside `src/` with the gate inside it; a held-out smoke range; a draft patch checked on a scratch copy; the J150 top row of every frozen world is revenue plus costs; nothing is adopted (2026-12-01)

Post-freeze entry, exploratory, continuing D084 and D094. No frozen file is
edited: nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`,
`AGENTS.md`, `taxonomy.json` and no sealed result input. No gate file is
rewritten, no episode was run, read or rescored and no reported number
changes. Every reading below is a field of `results/v3x_seed521/REPORT.json`,
written by `scripts/v3x_overlay_report.py build`; the artifact is cited
instead of the value. The note is `docs/V3X_SEED521_OVERLAY.md`. If the
integration renumbers this entry, the lane number is the one in the worker
branch.

D084 and D094 measured four proposed changes one at a time and named two
more. This entry authorises one addition outside the frozen paths: an
overlay that composes them and can build and gate a world.

- **The overlay** (`scripts/v3x_overlay.py`, id `x521.1`). Four switches:
  `INV-J100-AGG` with a new `INV-J150-I355` (findings added to the frozen
  `recompute`), one stream per injector, debit-positive J100 and J150
  aggregates, and the J100 no-op guard. Module attributes of the frozen
  generator are swapped in memory and restored; with no switch the result is
  the frozen generator's
  (`development_range_8001_8060.each_switch_alone_against_the_frozen_generator`).
  A world it writes carries a label that is not a generator version
  (`overlay.gen_label`).
- **The gate is inside generation.** `generate()` first checks, on the
  seed's defect-free world, that every J100 and J150 row is read by a named
  rule and that the overlay oracle is silent; then builds, emits, gates, and
  deletes the world on a miss. This is the guard D084 §6 asked a later
  registration to have. A test runs the overlay generator with the frozen
  oracle as its gate, forces the break onto an aggregate row, and checks
  that the D054/D069 miss is raised and nothing is left on disk.
- **A held-out range, named before it was built.** `PROTOCOL.json` (seeds
  8101–8160, seven pass rules, the readings without a rule, hashes of the
  code) was committed before any script built a world of that range; `build`
  refuses otherwise. The verdict per rule is `protocol.verdict`, and files
  changed after the protocol are
  `protocol.hashed_files_changed_since_the_protocol`. A pass confers
  nothing: the overlay is not the engine and D056's condition is a fix under
  `src/` in a dated entry, which this is not. Where no break lands on a
  synthetic row the frozen oracle passes the same worlds
  (`held_out_range_8101_8160.generation.*.frozen_oracle_on_the_same_worlds`,
  `j100_breaks_on_synthetic_rows`); the reading that does not depend on the
  draw is `every_candidate_row_broken_in_turn`.
- **A draft patch, not applied.** `migration/gen3_draft/src.patch` is D084
  §5 written out. It is applied to a scratch copy of `src/`; an interpreter
  importing only that copy writes worlds that are compared with the
  overlay's (`held_out_range_8101_8160.patched_src`). The frozen suite was
  not run against the copy.
- **Found on the way, not fixed: the J150 top row.** `forge.ledger.j150_rows`
  adds nature-signed balances, so row `4` over revenue and cost accounts is
  their sum. Unlike the J100 contra-account case of D084 this is not latent:
  it holds in every defect-free world rebuilt from the four ranges tried
  (`frozen_generator_j150`). No frozen rule reads J150 and no injector
  targets it, so no gate, defect or deterministic floor depends on it. The
  row is in the ECD every agent arm read; whether an agent flagged it and
  was priced a false positive for it was not examined. D094's "no 2.2
  world's books change" holds for `j100_rows` only: with the J150 change
  every world's books differ in that row.
- **Seeds 8101–8160 are spent**, with 8001–8060. A later registration must
  not draw confirmatory seeds from either.
- **Status of seeds 601–660 and of every reported result: unchanged.** Their
  defect-free rebuilds were read for J150 and I355 only, and the three
  D054/D069 worlds for the J100 row (`d054_d069_seeds_design_check`); both
  are design checks (D056).

Not done, and not claimed:

- The fix. `src/` is as it was; `make validate` gates the frozen oracle.
- Any arm, floor or agent on an overlay world; any scoring. The change in
  the `malha_rules` floor that D084 predicts is unmeasured.
- Any reading of committed episodes for flags on the J150 top row.
- `mild_scan`, `noisy_scan`.
- The gate-at-generation code for `src/` (the patch holds the engine and
  generator edits only), and the list of 2.2-pinned tests the patch breaks.

Tests: `tests/test_v3x_seed521_overlay.py`. `make seed521-overlay-check`
rebuilds the report and fails on drift (minutes).

Reversal clause: if a clone does not rebuild the report (`build --check`),
the readings are withdrawn for that clone's platform. If a world of
8101–8160 is shown to have been built before the protocol commit, the
held-out claim is withdrawn and the range is read as development. If the
J150 reading is shown wrong for a committed world, it is withdrawn by a
dated entry. Removing the two scripts, the test, the note, the patch, the
report directory and the three Makefile targets restores the previous state;
no registered artifact depends on them.

## D100 (wave-5 lane `d097-framing-precision`) — POST HOC: two wordings corrected against their own artifacts: "under no repricing is the hybrid ahead" (D097) and "a partial replicate" (D088) (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`, and no
sealed result input. No episode was run, rerun, dropped or rescored. No
registered point, interval or decision changes, and no post hoc figure
changes either: `results/v22/posthoc_tax_base/tax_base_sensitivity.json` and
`results/v3_overlay/replicate/ANALYSIS.json` are byte-identical to what D097
and D088 committed. Only words change, and the generated text they now rest
on. Numbers are not repeated here. D097 and D088 are left as written; this
entry is the correction; a superseded sentence stays where it was written.

Both findings are items of the wave-4 independent verifier's report (not
blocking, items 1 and 2).

- **D097, the sentence that was wrong.** D097 (b) says "under no repricing is
  the hybrid ahead", and the paper's closing sentence of the same paragraph
  said the H1 mean favours the hybrid "only above a principal that no rate
  named here reaches". D097's own table has one repricing in which the H1
  mean is on the hybrid's side: the sum of the rates priced as tax and fine,
  which the entry and the paper name as a reading and call a ceiling. There
  H1 is not resolved; the interval includes zero. The sentences are true
  only if "ahead" means an interval that excludes zero, or if the ceiling is
  not counted among the rates, and neither sentence said so. The error ran
  against the agent arm.
- **What D097 (b) should be read as.** The H1 mean, which favours the hybrid
  as registered, changes sign inside the range of the rates. Under no
  repricing does the H1 interval exclude zero in the hybrid's favour. The
  mean is on the hybrid's side in exactly one repricing, the ceiling priced
  as tax and fine, unresolved; it is on the floor's side in every other, and
  at the lowest rate the interval excludes zero in the floor's favour under
  both pricings. Neither single rate reaches the principal at which the mean
  changes sign; only their sum does. Symmetrically for (c): the H5 mean is on
  the agent's side in every repricing but one, the lowest rate priced as the
  fine alone, where it is on the floor's side and unresolved.
- **Why this does not soften D097.** The ceiling charges every named rate on
  the whole value of every repriced document; it is an upper bound and not a
  reading of any one class, and D097's limits already say so. The hybrid is
  resolved ahead under no repricing and under the registered loss. The floor
  is resolved ahead under two. What D097 means, its consequence for a later
  registration and its limits stand unchanged. The paper's abstract,
  limitations and conclusion keep the sentences D097 put there.
- **How the corrected wording is held to the artifact.**
  `scripts/posthoc_tax_base.py` gains `mean_sides`, which reads the committed
  readings and reports, per hypothesis, in how many repricings the mean is on
  each side and in how many the interval excludes zero on each side. It
  writes a section of the generated `SUMMARY.md` that names those repricings
  and four macros in `paper/tables/v22_tax_base_macros.tex`. The JSON
  artifact gains no field. `guards` now stops the build if the set of
  repricings with the H1 mean on the hybrid's side is anything but the
  ceiling priced as tax and fine, if the set with the H5 mean on the floor's
  side is anything but the lowest rate priced as the fine alone, if an
  interval ever excludes zero on the side the prose says it does not, or if
  a mean is on a side its multiplier does not put it relative to the sign
  change. The paper's two sentences in the D097 paragraph are rewritten with
  those macros; the verdict counts are now stated as counts of intervals,
  and the side of the mean separately.
- **D088, the description that was wrong.** `docs/W4_INTEGRATION_REPORT.md`
  described D088 in its table as "a partial replicate". D088's generated
  report has episode 1 in both conditions for every eligible pair, is not
  marked interim, and lists no incomplete seed. D088's own entry never said
  partial. The table cell now says what the replicate does not show (one
  cell, one model family, one noise level, not evidence about a registered
  hypothesis, provider rows not reproducible without credentials) and
  records what it said before. Nothing under `results/v3_overlay/` is
  touched.
- **Tests.** `tests/test_framing_precision.py`: D097 and D088 are still in
  `docs/DECISIONS.md` with the sentences they had; the corrected sentences
  are in the paper and the superseded one is not; the side-of-the-mean
  counts in the macros and in `SUMMARY.md` are recomputed from the JSON; the
  wave-4 report's D088 cell agrees with `ANALYSIS.json` (every eligible pair
  has episode 1, not interim) and would fail if the replicate were
  incomplete. `tests/test_posthoc_tax_base.py` is unchanged and still
  compares the macros, summary and table with a render of the artifact.
- **Regenerated.** The decision-range macro (D073), `paper/malha.pdf`, the
  arXiv manifest (D075) and the paper preflight (D085, D096), because the
  paper source and the last decision number changed. The release and
  Hugging Face indexes are not rebuilt in this lane: by D098's ordering they
  are built at the integrated head, and `make hf-fresh` was already stale
  there.
- **Limits.** Post hoc, as D097 is. A wording correction: it adds no
  evidence. Which rate belongs to which class is still a legal judgment not
  made and not reviewed by a tax professional. The legacy-pool tables are
  still not repriced.

Reversal clause: revert the two paper sentences, the table cell, the
`mean_sides` function with its section, macros and guards, and the test, and
regenerate; D097 and D088 are then read as written, with the verifier's two
items open again. If the integrator renumbers this entry, the number changes
here, in the test and in nothing generated.

## D101 (wave-5 lane `adversarial-statutory-frame`) — POST HOC: the art. 12 pieces are charged unreduced and per defect, which is neither the contract's default nor the article's period; the registered contrasts are repriced and keep their readings (2026-12-01)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`, and no
sealed result input. No episode was run, rerun, dropped or rescored; no
registered point, interval or decision changes. Numbers are not repeated here;
they are in `results/v22/posthoc_art12/art12_reading.json` and its generated
`SUMMARY.md`.

- **The hole.** D097 repriced the substantive term and left the other half of
  the loss alone with the sentence "The art. 12 amounts in the loss are the
  statute"; the paper repeated it. Read against the frozen contract and the
  article, three things in those pieces are not what either says. (a) The
  contract states that the reduction for a defect regularised before an
  official procedure "is the default profile" (`CONTRACTS.md`, the paragraph
  under the fine table). `src/malha/eval/loss.py` defines that factor as
  `PRE_PROCEDURE_FACTOR` and never applies it: every art. 12 piece is charged
  at the unreduced amount. No earlier entry records the difference. (b) The
  same contract paragraph gives a second factor for a defect corrected inside
  the deadline of a notice. The article reduces the fine *to* 75% in that case
  (Lei 8.218/1991, art. 12, parágrafo único, II, wording of Lei 13.670/2018);
  the contract's figure reads it as a reduction *by* 75%. No code uses it. The
  contract's table heading asks for the article to be cited and never
  paraphrased. (c) Item I is a fine on the gross revenue of the period the
  bookkeeping refers to, for not meeting the presentation requirements, and
  the limit in item II is a share of that same revenue. The loss charges item
  I once for each missed defect and applies the limit to each defect. D097
  listed (c) among its limits and counted worlds; it did not reprice it.
- **What was done.** `scripts/posthoc_art12_reading.py`, outside `src/`, splits
  the frozen formula into its art. 12 piece and its `P_aut` piece and asserts
  that, with nothing changed, it equals the frozen function on every defect of
  every committed row and reproduces each registered point and interval. It
  then prices the art. 12 pieces at the two factors of the parágrafo único
  (the halved one is the frozen constant, imported; the 75% is the one typed
  figure, with its article), per missed defect or once per world, and adds
  three joint rows with the D097 tax-and-fine multipliers, which are imported
  from `scripts/posthoc_tax_base.py` and not retyped. Matching goes through
  the registered scoring path and statistics are the registered ones. The
  article's text is quoted in the artifact with its source, retrieval date and
  the hash of the page read. The build asserts that the contract sentences it
  quotes are in `CONTRACTS.md` and that the constant's name occurs once in the
  frozen loss. No world is read; `--check` compares the committed outputs with
  a fresh build.
- **What it found (directions only).** (a) Under every art. 12 reading tried,
  with the substantive term as registered, all five registered contrasts keep
  their registered readings; the points move by a small part of their
  intervals. The attack does not change a result. (b) Charging once per world
  instead of per defect lowers the injected exposure in a few worlds and
  leaves every contrast where it was. (c) With the D097 principal on top, the
  readings are the ones D097 reported for the same rates: H1 favours the floor
  and H5 is not resolved at the lowest rate; at the two higher rates H1 is not
  resolved and H5 is kept. (d) The art. 12 pieces hold about half of the
  injected exposure on the regenerated pool, nearly all of it presentation
  fines. Together with D097 this means neither half of the priced exposure is
  a statutory amount as charged: one half sits above any statutory reading of
  its principal, the other is the article's rate without its reduction and
  without its period.
- **What it means.** The sentence "the art. 12 amounts are the statute" is
  withdrawn and replaced by what holds: the pieces use the article's rates.
  The v2.2 contrasts do not depend on the difference. Loss *levels* do: every
  per-arm expected loss, and every share of exposure recovered, in every table
  scales with the factor on the part that is presentation and operation
  fines. Those tables were not repriced and should be read as priced at the
  unreduced amount per defect.
- **Limits.** Post hoc: the readings were chosen after the registered results
  and D097 were seen. The factor cannot be told apart from a probability that
  the art. 12 fine is assessed at all, which the loss sets to one while it
  sets `P_aut` between 0.05 and 0.40; that asymmetry is a declared feature of
  the loss, not examined beyond the factor. Which reduction applies to a
  defect that was filed and found later is a legal judgment not made here.
  "Once per world" treats the ECD and the EFD-Contribuições of a world as one
  filing on the annual revenue; two filings allow two presentation fines, and
  the monthly base of the EFD-Contribuições, which the committed rows do not
  carry, would lower the fine on that file. Whether the item II fine is
  charged together with the 75% fine on the same operation is not examined.
  The false-positive price is held at its registered value. Only the five
  registered primary contrasts of v2.2 are repriced. Not reviewed by a tax
  professional. The article was read from the Câmara dos Deputados' updated
  text; the Planalto page the paper cites did not answer from this machine.
- **Consequence for a later registration (adds to D056 (c) and D097).** Before
  any world of a new range is generated: state which reduction of the
  parágrafo único the loss applies and apply it in code; charge item I per
  filing and period, with the period's revenue as base; state the probability
  of assessment for the art. 12 pieces next to `P_aut`; correct the notice
  factor in the contract. `src/` and `CONTRACTS.md` stay as they are until
  then.
- **Where it is carried.** `paper/malha.tex` (the loss-model paragraph, the
  sentence of the D097 paragraph that said the amounts are the statute, the
  pricing limitation), through generated macros
  `paper/tables/v22_art12_macros.tex`; `README.md`, `docs/HANDOFF.md` and
  `docs/RED-TEAM.md` point to the artifact without figures.
  `scripts/rebuild_v22.sh` runs the builder; `scripts/paper_preflight.py`
  learns the macro prefix; `tests/test_posthoc_art12.py` checks the identity
  with the frozen function, the unchanged registered readings, the inputs, the
  quoted contract sentences, the directions the prose states and the macros.
  The abstract still says the audit is priced "in the fines the law charges";
  it was left as it is and the loss-model paragraph now qualifies it.
- **Numbering.** Written on the worker branch as the next free number. If the
  integration renumbers it (D067 rule), the number changes in the files this
  lane added or changed and nowhere else.

Reversal clause: delete `scripts/posthoc_art12_reading.py`,
`results/v22/posthoc_art12/`, `paper/tables/v22_art12_macros.tex`, the test,
the rebuild line, the prefix in `scripts/paper_preflight.py` and the paper
passages that use `\vat` macros, and restore the sentence of the D097
paragraph. If a tax professional's reading of art. 12 for these filings is
later registered, this entry stays as a record of the scalar repricing and is
superseded for anything that reading covers.

## D102 (wave-5 lane `fp-blinding-correction`) — POST HOC: reviewers read the false-positive claims without the label the pipeline puts in front of a handed-over finding; origin guesses are frozen with the verdicts; the program still guesses the origin, and that stays in the report; still no human verdict (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. The D064 population, sample, sheets, key, report and tables, the D071
evidence and evidence sheets, the D082 readiness files, checklists and
practice set, and the D092 live record and blinding report are byte-identical
to before. No episode was run or rescored and no reported number changes.
Numbers are not repeated here; each bullet names the artifact that holds
them.

- **What was open.** D092 measured that the origin of a sampled false
  positive (handed over by the deterministic pre-pass, or the model's own) can
  be guessed from the blind sheet, and changed nothing about what a reviewer
  reads. Part of what gives the origin away is not the claim. When the
  environment hands a finding over (`src/malha/env/env.py`, frozen), it writes
  a label in front of the finding's text: a rule identifier, the name of the
  rule set, or the mark of a confirmed warning with its number. The label
  states where the finding came from and no fact about the world. It was on
  the sheet, on the committed evidence sheets, in the reading packet, on the
  review screen and in the origin question.
- **The blind view.** `scripts/fp_blind_view.py` defines what a reviewer is
  shown: the issued claim text with that label taken off the front. One
  function, applied to every row of every set, reading the claim text only;
  a row without a label comes out byte for byte as issued. It does not
  rewrite, shorten or normalise a claim. It never opens the key or the
  population. The view is used by the item screen of `fp_review.py` (review,
  rehearse, checklist), by the evidence sheet paged there, by
  `fp_blinding_audit.py guess`, and by a reading packet
  (`fp_blind_view.py packet`). Committed under
  `results/v22/fp_audit/blind_view/`: the three sheets in the view with the
  issued columns only, and a manifest of source and output hashes. The
  manifest does not say which rows changed; that would be a list of origins.
- **Evidence integrity.** Nothing issued is rewritten. A verdict is filed on
  the issued row with the claim text as issued; the review tool writes it. The
  intake checker's comparison of issued columns, the claim hashes in the
  evidence, the estimator and the D092 live record are untouched, and a test
  asserts the issued files have no change.
- **Fixed by this entry, before any verdict or guess exists.** The label
  patterns and the list of label words searched for anywhere in a text
  (constants at the top of `fp_blind_view.py`; their hash is in the
  manifest). That the residual is measured with the D092 guesser, column
  sets, scoring, baseline, statistic, permutation count and seed, imported
  and not redefined. The sub-analysis: the same guess of origin restricted to
  the claimed classes that both origins use among the sampled items. The
  table of verdicts by true origin and by whether the reviewer identified the
  origin (a wrong guess and `cannot tell` both count as not identified), as
  counts of items and of items with a code that counts as defensible.
- **Packet validation.** `fp_blind_view.py packet-check` asks everything the
  D092 packet check asks and, in addition, that every page is the evidence
  sheet as shown in the view and that no page and no index carries a label
  word. The D092 check and the record it wrote are unchanged. A packet built
  the D071 way fails the new check.
- **Attestation.** One more question, and one more required key in
  `<id>.attest.json`: whether the reviewer read any claim other than as the
  tool or the blind packet showed it. Yes is a disclosure reported with the
  audit (W10), not an error. No attestation existed, so none is invalidated.
- **Reconciliation.** `reconcile lock` now also records the SHA-256 of each
  rater's origin-guess file and refuses if one is missing, unless
  `--allow-no-guess` is given; the lock then names who had none and `check`
  warns (R04). `check` fails if a guess file is added, changed or removed
  after the lock. `guess` is refused once a lock names the reviewer. Reason:
  a guess made after two raters have talked measures what they told each
  other. `fp_review.py` hashes the guess file and never parses it.
- **What was found, and it is negative.**
  `results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.md` (by
  `scripts/fp_blind_view_audit.py`, which opens the key and prints counts and
  accuracies only). The label words are gone from every sheet row and every
  evidence sheet as shown. The program's balanced accuracy for origin is not
  lower on the view than on the issued sheet, for any column set, overall or
  inside the shared classes: the claimed class, the number and kind of
  citations and the wording of a rule's finding still differ from a model's,
  and those are the claim. The view therefore removes the one cue that told a
  reader the origin outright and does not make the sheet blind to origin.
  D092's reading stands: a difference between verdicts by origin cannot be
  read as free of the reviewer's expectation.
- **What this does not show.** The D092 guesser treats a label as a few more
  words; a person reads it as a statement. So the unchanged accuracy does not
  show the label was harmless to a reader, and no number here shows the view
  helps one. That needs verdicts and reviewers' guesses, and there are none.
- **Not written.** No cue, token, class name, item, per-item guess or
  per-item label, and no list of changed rows; a test checks the committed
  files for item ids, claim hashes, verdict codes, class names and label
  words.
- **What this is not.** No verdict and no guess was entered, by a person or a
  program; `verdicts/`, `reconciliation/` and `blinding/` hold no reviewer
  file and `fp_audit.json` says `not_done`. Sheets, guess files, locks and
  terminal answers in `tests/test_v22_fp_blind_view.py` are fixtures in
  temporary directories with answers chosen by position.
- **Limits.** A reviewer who opens the issued CSV or the committed evidence
  sheets sees the label; the attestation asks and cannot check. The patterns
  cover the labels the environment writes today; a new rule family would need
  a new entry, and the label-word search would report it as left over. The
  lock is a hash: it shows a guess file changed after the lock, not that the
  raters did not talk before it. Inside the shared classes one origin has few
  items.

Reversal clause: delete `scripts/fp_blind_view.py`,
`scripts/fp_blind_view_audit.py`, `results/v22/fp_audit/blind_view/`,
`tests/test_v22_fp_blind_view.py`, the three Makefile targets, the two lines
in `scripts/rebuild_v22.sh`, and the paragraphs added to `docs/FP_AUDIT.md`,
`docs/FP_AUDIT_INSTRUMENT.md`, `docs/FP_AUDIT_REVIEWER.md` and the READMEs
under `results/v22/fp_audit/`; restore the verbatim claim text in
`render_item`, the paged sheet and `guess`; drop the fourth attestation key,
W10, the guess hashes of the lock and R04, with the fixture changes in
`tests/test_v22_fp_instrument.py` and `tests/test_v22_fp_evidence.py`. D064,
D071, D082 and D092 are then as they were. If a label pattern or the
label-word list must change after a reviewer has started, the view gets a new
name, the old sheets are kept beside the new, and each session log already
says which view an item was shown in. If the D092 guesser changes, D092's
own clause applies and this report is rebuilt beside the old one. A lock
written before this entry has no guess hashes and is checked as it was.

## D103 (wave-5 lane `preregv3-provenance-close`) — POST HOC: the whole closure of the recorded `prereg-v3` tag is committed and rebuilt by git; the release gates are run over the tagged history and fail; the tag is not pushed, and the registration is still not dated (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created under a new
identifier, signed, moved, deleted or pushed, no date was set by hand, and
nothing was sent to a timestamping service, a deposit or a venue.** Counts
are in the generated files named below, not here.

- **What D093 left open.** D093 committed the tag object, the commit object
  and the trees on the paths to five files, and left runbook case A2 (push
  the original tag object) to the owner with one condition: run the release
  gates on the tagged commit and inspect its history first, and stop if that
  cannot be done. Two things were open. The recorded object existed in full
  on one machine only, so losing that checkout would have closed case A2 for
  good. And nobody had run the gates on the history the push would publish.
- **The object existed, with the recorded identifier.** The development
  checkout D093 read from still holds `refs/tags/prereg-v3`, and it is the
  recorded tag object. `scripts/prereg_v3_closure.py export` read every
  object the tag reaches (`rev-parse`, `rev-list`, `cat-file`; nothing is
  written there), recomputed each identifier from the raw bytes, and
  compared git's list of reachable objects with a walk of the graph by hand.
  The history behind the tag is the tagged commit and one parent, a root
  commit. `results/provenance/prereg_v3_closure.json` holds the tag, both
  commits and every tree, each filed under its identifier, and a table of
  every file by identifier, size and path.
- **The closure no longer depends on that machine.** Each file of the two
  commits is resolved from one of three places: a tracked file of this tree
  at the same path with the same bytes; a copy under
  `results/provenance/prereg_v3_closure_blobs/`, named by its identifier;
  or, for the files the privacy gate refuses to track, a commit and path on
  a public ref. `reconstruct` writes all of it into an empty bare
  repository, points `refs/tags/prereg-v3` there at the recorded object and
  has git verify it (`fsck --strict`, the count of reachable objects, the
  tag, commit and tree identifiers). It ran here and passed; the set of
  objects it produced is the set read from the development checkout.
  `tests/test_prereg_v3_closure.py` reruns it. This rebuilds the recorded
  object from its recorded bytes; it is not a tag made later under the
  registered name, which the runbook forbids and the D083 gate refuses.
- **What the complete file list adds to D093.** D093 showed that the tree
  of the tagged commit has no pool directory and no episode file under
  `results/v22/`, read from the trees on five paths. The closure has every
  path of both commits: neither holds a file of a generator-2.2 pool, shard
  directory, trajectory store or episode file, and the registration text,
  the contrasts and the designs are among the files the tagged commit added.
  As in D093 this is a statement about committed content. A commit says
  nothing about a working directory, and nothing here is a date.
- **The gates were run on the tagged history, and they fail. This is a
  negative result for case A2 and is reported as one.** The release
  key-shape and privacy scanners (`scripts/release_gate.py`, D060) were run
  over every file of both commits, the commit and tag messages and the
  identity lines. Messages: no finding. Identity lines: the hosting
  service's no-reply address only. Files that were on no public ref before
  this entry: no finding. Two files fail the privacy gate on the rule
  `workspace_id`: `results/v2/episodes_v21.jsonl` and
  `results/v2/episodes_v21_leakfree.jsonl`, as they were before D055
  redacted the provider workspace id in them. Both are already public, on
  the ref `v21-corrected-snapshot-20261129`; D060 and D055 say the ids
  remain in git history. The occurrence counts and the digest prefix are in
  the closure file and in the generated block of
  `docs/PREREG_V3_TAG_RUNBOOK.md`, section A2; no matched text is stored.
- **Why the tag was not pushed.** The script derives one of three verdicts
  and the committed one is `owner_waiver_required`: the gates fail, and
  every finding is in a file another public ref already holds. A push would
  publish no match that is not already public. It would also add a tag,
  under the registration's name, whose history the repository's own privacy
  gate refuses, and a tag keeps those files reachable for as long as it
  exists. Accepting that is the owner's decision, the runbook's rule for A2
  was to stop when the history is not clean, and this lane's instructions
  allowed pushing its own branch only. The script has no command that
  pushes. The remote was read (`git ls-remote --tags`) before this entry
  was written and holds no `prereg-v3`; the tag audit
  (`results/provenance/tag_audit.json`) is unchanged and was not rerun.
- **What was disclosed by committing the closure.** The embedded copies are
  files of the two commits that this tree no longer holds at the same path
  with the same bytes: earlier versions of documents, source files, scripts
  and paper source, and built PDFs. Those that were on no public
  ref are listed in the closure file (`in_tree_at_export` false and
  `public_locator` null). All embedded files pass both gates, as tracked
  files under `make privacy-gate` and again under their original paths in
  `check`. The two files that fail are not copied into the tree.
- **Gate.** `scripts/prereg_v3_closure.py check` is added to
  `make provenance-gate`. It needs no git for what is in the tree. It fails
  on an object that does not hash to its identifier, an object the tag
  reaches that is absent, an object the tag does not reach, a difference
  from the sealed record or from the D093 bundle, an embedded file that is
  absent, altered, unlisted or has a gate finding, gate findings or a
  verdict that are not what the bytes give, and a runbook block that is not
  the rendering of the closure file.
- **Limits.** The closure was read from a checkout on a shared machine, not
  handed over by the owner; what vouches for it is that it hashes to the
  identifiers already committed in the sealed record. Git identifiers are
  SHA-1. The two gate-refused files are resolved only where the public ref
  that holds them is fetched; elsewhere `check` reports them as not
  resolvable, takes their findings from the closure file and passes, and
  `reconstruct` rebuilds the tag, commit and tree objects and reports the
  repository as incomplete. Whether a file was on a public ref was decided
  from the remote-tracking refs of the clone the export ran in. The gates
  match shapes (`docs/PROVENANCE.md`, section 3); a history that passes
  them is not thereby free of private content, and one that fails them on
  an already-public value is not thereby harmful. The times in the tag and
  commit objects are the authors' clock; D093's reading of the hosting
  service's log stands, and it orders nothing ahead of a measurement. The
  paper text is unchanged by this entry apart from the generated
  decision-range macro.

Reversal clause: to withdraw the closure, delete
`scripts/prereg_v3_closure.py`, its test,
`results/provenance/prereg_v3_closure.json`, the directory
`results/provenance/prereg_v3_closure_blobs/`, the `Makefile` line, the
generated block and the paragraphs that name this entry in
`docs/PREREG_V3_TAG_RUNBOOK.md`, and the bullet and table row in
`docs/PROVENANCE.md`; D093's bundle and proof are untouched by that. The
embedded copies stay in git history once pushed. Keep this entry in every
case. If the owner pushes the recorded tag object (from the development
checkout or from a `reconstruct` output), report it in a new entry that
names the verdict in force on that day and, when it is
`owner_waiver_required`, the findings by rule and file and the sentence
that they were accepted; rerun the tag audit and `provenance_consistency.py
build` then. A push does not turn the tag into a date: the remote would
record the day it received it, which is after the measurements.

## D104 (wave-5 lane `missing-cells-measurement`) — POST HOC: the `vlm/v22/mild_scan` transcript cell is completed and its two floors are scored outside the sealed inputs; the guard gains a stop between launches (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited and no file under `results/v22/glm_agent_shards`,
`results/v22/frontier_shards` or `results/v22/vlm_ocr_shards` is written. No
registered point, interval, decision or status changes, and no table, macro or
sentence of the paper or the README cites the new rows. Numbers are not
repeated here; they are in the generated files named below.

- **What was drawn, with the credential already present in the environment**
  (never printed or written). One invocation of
  `scripts/v22_missing_cells_cloud.sh --cells vlm/v22/mild_scan --max-usd 1
  --canary` on a fresh clone: environment, `prepare` (the confirmatory
  `mild_scan` pool regenerated in scratch, every world equal to its committed
  `POOL_MANIFEST.json` hash, then linked), dry run, guarded run, recount. The
  guarded run requested every transcript the cell still lacked and ended with
  exit 0 and an `end` row; it wrote no error row and passed no cap. Caps,
  charge and measured spend per launch, the commit it started from and the
  open counts before and after are in
  `results/v22/missing_cells/run_journal.jsonl`
  (`scripts/v22_missing_cells.py journal --check` exits 0). The request rows
  are appended to
  `results/v22/missing_cells/measured/vlm_ocr_shards/usage_confirmatory.jsonl`
  and the transcripts are under
  `results/v22/missing_cells/measured/vlm_ocr_shards/cache/confirmatory/`.
- **The cell is complete, and its transcripts span three sessions.** The cache
  now holds the transcripts the lane obtained before the freeze, those of D091
  and those of this run, on different dates through the same model route. The
  provider may have changed the model behind the route in between, and nothing
  here can tell. The usage rows carry no timestamp; the journal's batch rows
  are the only clock for this run's requests.
- **What was scored, with no model call.** `scripts/run_vlm_ocr_floor.py eval
  --noise mild_scan --pool-root results/v22/pool/confirmatory --pool-tag
  confirmatory --out-root results/v22/missing_cells/measured/vlm_ocr_shards
  --seeds 601-660 --strict` wrote
  `results/v22/missing_cells/measured/vlm_ocr_shards/episodes_confirmatory.jsonl`:
  the two stateless VLM-OCR floors (`ocr_rules_vlm`, `ocr_rules_book4_vlm`)
  and the three reference floors re-scored on the regenerated worlds. The
  command then exited non-zero, as `--strict` makes it, because the four
  Tesseract re-OCR arms have no cache under the post hoc directory; those arms
  are not part of this cell and no row was written for them; the subtle file
  of D081 holds the same five arms. `scripts/build_v22_missing_cells_measured.py` reads the file: counts,
  means and how many re-scored reference rows equal the sealed ones are in
  `results/v22/missing_cells/MEASURED.json` and
  `docs/V22_MISSING_CELLS_MEASURED.md`. The report adds no contrast row for
  this cell: its contrast table applies registered pairs only where an agent
  arm was measured post hoc, and none was on `mild_scan`.
- **Evidential status.** Post hoc and secondary. The floors are programs, so
  the scores are reproducible from the committed transcripts without a
  credential; the transcripts themselves are not reproducible without one.
  `results/v22/vlm_ocr_shards/logs/finalize.sh` was not run: it writes into the
  lane directory the sealed files were built from. The sealed episode file
  therefore still has no `mild_scan` row for the two VLM floors, and the paper
  still says what it said.
- **Guard change** (`scripts/v22_missing_cells.py`; tests in
  `tests/test_v22_missing_cells.py` and `tests/test_v22_missing_cells_e2e.py`,
  no model call in any test). D091 named "no graceful stop other than the
  caps" as a gap, after two of its runs were ended by terminating the runner
  child. `run --max-wall-min <M>` now stops between launches once the elapsed
  time plus the longest launch seen in the invocation would pass M minutes,
  and so does the presence of a stop file (`--stop-file`, default
  `results/generated/missing_cells.STOP`, never created or removed by the
  guard). Both end with exit 6 and an `end` row; a launch that has started is
  never interrupted. Batch rows carry `launch_wall_s` and the `end` row
  `wall_s`. The transcript run above was made before this change, from the
  commit its `start` row names.
- **Known gaps left open.** A launch terminated from outside is still
  journalled with zero measured spend; the wall limit is checked between
  launches, so one launch can run past it; an overloaded-service 429 is still
  treated as a closed window. The legacy-pool hybrid cell stays blocked (no
  committed manifest, pool not regenerable from this tree).
- **Not done.** The new rows are not merged into any sealed file, not added to
  the Hugging Face or arXiv packages, and not cited in the paper.

Reversal clause: delete
`results/v22/missing_cells/measured/vlm_ocr_shards/episodes_confirmatory.jsonl`
and the transcript files and usage rows this run added (the commit that added
them lists them), and rerun `scripts/v22_missing_cells.py plan` and
`scripts/build_v22_missing_cells_measured.py`; the ledger then shows the cell
as D091 left it. The journal rows stay, as a record that the calls were made.
The guard change can be withdrawn separately by reverting
`scripts/v22_missing_cells.py` and `scripts/v22_missing_cells_cloud.sh` to
their D091 state; both options are off by default and the stop file does not
exist unless an operator creates it.

## D105 (wave-5 lane `missing-cells-measurement`) — POST HOC: the `agent_v2_ledger+deepseek` cell is advanced and not completed; the provider's weekly usage limit closed the run (2026-12-01)

Post-freeze entry. No frozen file and no sealed result input is edited; no
file under `results/v22/frontier_shards` is written. No registered point,
interval, decision or status changes, and nothing in the paper or the README
cites the new rows. Numbers are not repeated here.

- **What was drawn, with the credential already present in the environment**
  (never printed or written). After `prepare` regenerated the confirmatory
  `noisy_scan` pool and every world matched its committed hash, one
  invocation of `scripts/v22_missing_cells.py run` on the two `deepseek`
  frontier cells, with a token cap, `--headroom 1.5`, `--canary` and
  `--max-wall-min` (D104), started from the commit its `start` row names.
  It added successful episodes to
  `agent/v22/noisy_scan/agent_v2_ledger+deepseek` and then stopped with exit
  75 and an `end` row: the provider answered HTTP 429 with a message saying
  the weekly usage limit of the subscription was reached and naming a reset
  several days away. The quota error rows are in the shard file under
  `results/v22/missing_cells/measured/frontier_shards/`; counts are in
  `docs/V22_MISSING_CELLS.md`, caps and spend in
  `results/v22/missing_cells/run_journal.jsonl`.
- **Neither frontier cell is complete.** `agent_v2_sql+deepseek` drew no row
  in this run. Under the lane's `SPEC.md` rule the ledger cell is still below
  the number of paired worlds a reading needs, so
  `docs/V22_MISSING_CELLS_FRONTIER.md` (regenerated) still draws nothing. The
  ledger rows now come from three sessions on two dates.
- **Hygiene.** The quota error strings embedded the account's workspace
  identifier. `scripts/scrub_provider_ids.py` (D055) replaced it before the
  commit and recorded the digests in `results/v22/hygiene/scrub_manifest.json`;
  no row, score or token count changed.
- **Validation of this lane, stated as it is.** The missing-cells tests, lint,
  the privacy gate and the provenance gate were run at the head. The full
  test suite was not completed in this lane: the shared machine was loaded
  and the run was stopped for wall-clock reasons before it finished.
- **Still open.** The open counts are in `docs/V22_MISSING_CELLS.md`.
  The same command resumes after the provider's reset; finished worlds are
  skipped. The legacy-pool hybrid cell stays blocked.

Reversal clause: restore the ledger shard file and its `.runs.jsonl` sidecar
under `results/v22/missing_cells/measured/frontier_shards/` to their D091
state and rerun `scripts/v22_missing_cells.py plan`,
`scripts/build_v22_frontier_posthoc.py`, `scripts/v22_missing_cells_backtest.py`
and `scripts/build_v22_missing_cells_measured.py`. The journal rows stay.

## D106 — one writer per generated v2.2 table; the arXiv packager leaves /tmp (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No committed table, figure,
macro or summary changed by a byte: the files this entry is about were
already the ones the last writer leaves, and they still are. Numbers are not
repeated here.

- **What was wrong.** `scripts/rebuild_v22.sh` runs
  `scripts/build_v22_tables.py` and, later, `scripts/build_v22_paper.py`. Both
  wrote `results/v22/tables/v22_contrasts.tex`, `v22_api_costs.tex` and
  `v22_frontier.tex`, from different inputs and with different columns: the
  first from `results/v22/analysis.json` alone, the second also from the
  registered analysis, the transcription usage report and the frontier
  lane's rows. The committed files are the second script's, which is what
  the paper reads. So between the two steps the tree held three tables that
  are not the committed ones, and running the first script by itself, which
  `docs/V22_RUNNER.md` documents, left `results/v22/tables/` differing from
  the copies under `paper/tables/` and from the commit. `make repro-v22`
  could not see it: it compares the tree once, after the last step. Of the
  three, only `v22_contrasts.tex` was held to its generator by a test.
- **The rule now.** One script writes each table file. The names each script
  owns are a tuple in it (`TABLES` in both); `build_v22_paper.py` refuses to
  load when the two overlap, and each script stops before writing when the
  tables it built are not the tables it lists. `build_v22_tables.py` writes
  its six and no longer writes the three. Its analysis-only versions of the
  three remain, as drafts for watching a run before the other inputs exist:
  `--draft-tables` writes them to `<out-dir>/tables/draft/`, never to
  `--paper-tables-dir`; the rebuild does not pass the flag and no draft is
  committed. This is an ownership change, not a merge of the two generators:
  the two versions answer different questions and no attempt was made to make
  them equal.
- **The audit.** `scripts/audit_v22_writers.py` (`make writers-audit`, `make
  writers-check`) copies the tracked tree into a scratch repository, runs
  each step of `scripts/rebuild_v22.sh` alone and in order, and records after
  each step the files it wrote and the files that differ from the audited
  tree. A file that differs after any step fails unless the script's `STAGED`
  list names it with its writers and the reason; a declaration nothing uses
  fails too. The report it writes is `results/v22/WRITERS.json`; it carries no time,
  host path or commit. **No report is committed with this entry.** The one
  full run started for it was stopped during its third step, on a shared
  machine too loaded to finish it in the time available, so the audit has
  no result on this tree: neither a pass nor a fail. `STAGED` is empty
  because nothing has been observed, not because nothing is staged.
- **What the audit is not.** A run, on one machine, of the steps the
  rebuild script lists. It says nothing about a script the rebuild does not
  run, and nothing about whether a number is right. It was not run on the
  tree before this change either, so there is no before-and-after pair; that
  the two scripts' versions of the three tables differ is shown instead by a
  test that builds the drafts from the committed analysis and compares them
  with the committed files, and the audit's failure on that pattern by a test
  on a two-step toy repository. The audit takes as long as the rebuild and is
  not a prerequisite of `make validate` or a step of any tier of
  `scripts/ci_validate.py`; `make validate` runs only the tests. While no report is
  committed the test that reads it is skipped, with that reason; once one
  is committed the test holds it to the current list of steps, so a step
  added to `scripts/rebuild_v22.sh` then fails `make validate` until `make
  writers-audit` is rerun. The full test suite and `make repro-v22` were
  also not completed on this tree, for the same reason; the tests named
  below were run and pass.
- **Tests.** `tests/test_v22_table_writers.py`: the two lists are disjoint;
  every committed table's first line names its one writer and the two copies
  agree; the committed cost, frontier and contrast tables and
  `results/v22/cost_summary.json` are what the paper builder writes now; the
  table builder run on committed rows leaves files of the three names
  untouched, with and without `--draft-tables`; moving one of the three
  names back into the table builder's list stops both scripts.
  `tests/test_v22_runner.py` reads the frontier draft where it read the
  table. No test was removed or loosened.
- **The arXiv packager.** `scripts/package_arxiv.py` wrote, by default, to
  one fixed file under `/tmp`, so two runs on one machine, from any two
  checkouts, wrote the same path (listed as a limit in
  `docs/W4_INTEGRATION_REPORT.md`). The default is now
  `results/generated/arxiv/malha-arxiv-src.tar.gz` inside the checkout, which
  git ignores, and the tarball is written under a unique temporary name next
  to its destination and renamed into place. `scripts/verify_arxiv_package.py`
  always passed `--out` and is unchanged, as are the package's bytes and
  `paper/arxiv/MANIFEST.json`. Other scripts that name `/tmp` in a usage
  line or that belong to the retired v2 training chain were not changed.

Reversal clause: delete the `TABLES` and `DRAFT_TABLES` tuples and the two
checks, restore the three names to the table builder's output, and withdraw
`scripts/audit_v22_writers.py`, `results/v22/WRITERS.json`, the two make
targets and `tests/test_v22_table_writers.py`; the committed tables do not
change, because the last writer is the same. Restore the packager's default
by one line. If the two generators of a shared table are ever made equal,
the draft and the test that says they differ should go with this entry's
second bullet.

## D107 (wave-5 lane `hf-ordering-release`) — the order in which a release head is closed; a closure verdict that can hold at one commit; `make hf-publish` asks for it (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; hashes,
counts and what the remotes held are in the generated files named below.
Nothing was tagged, deposited, submitted or opened as a pull request, and
**nothing was uploaded**: this machine holds no Hugging Face credential.

Context. D098 recorded two closures that could not both hold at one commit:
the CI receipts (D080, D090) and the cross-gzip receipt (D089) are committed
after the release indexes (D074, D079), and `make hf-fresh` (D095) counts
them as changes since the index. The wave-4 verifier found the head with
`make ci-receipt-check` failing, `make hf-fresh` stale, and `make hf-publish`
usable only with `--allow-stale`, which asks nothing about the head. D098 was
right not to make `hf-fresh` overlook those paths. What was missing is a
statement of which files are written about a commit, in what order, and what
each of them is allowed to name.

- **Layers.** `scripts/release_ordering.py` fixes four, in order: `index`
  (`release/`), `preflight` (the two paper preflight files), `cross_gzip`
  (the D089 receipt and its note), `ci` (`results/ci/`). Every other tracked
  path is source. A layer file names the source commit, or a hash of the tree
  without its own layer and the ones after it. It never names the commit
  that carries it.
- **Verdict.** `make release-order` reads git and the committed files, builds
  nothing, and says `closed`, `open`, `stale` or `broken`. `closed` means:
  both indexes name one commit that HEAD descends from; HEAD differs from it
  only in layer paths; the committed upload plan is for that commit and has
  no blocker; the preflight quotes it (D095's check); the cross-gzip receipt
  was measured from it and holds with the builders HEAD has (D089's check);
  the three CI receipts are green and about the contents of HEAD (D080's
  check). These are the existing checks, unrelaxed, plus the comparison of
  source digests. Because each reads contents, the order needs no separate
  enforcement: a layer that is rebuilt changes what the later receipts are
  about. At the wave-4 head the command reports `open`, by the CI layer
  alone, which is the verifier's blocking finding.
- **Closure record.** At a head where every layer holds, `make release-close`
  rebuilds the folder from the index's commit, requires byte equality with
  the committed index (D079), reads the dataset repository and the source
  repository without a token, checks the planned commands against an
  endpoint where nothing listens, and stops before any upload whether or not
  a credential is present. It plans into a scratch copy of the index, so no
  committed file is rewritten. It writes `results/ci/RELEASE_CLOSURE.json`
  and its rendering. The record is in the last layer, names the source
  commit and content hashes, and lists by layer the paths HEAD has that the
  published bundles lack or hold as they were at the source commit.
  `make release-closure-check` re-derives the commit-determined part and
  refuses a record about another tree, a record that names a commit of its
  own, and a record whose dry run does not say that nothing was uploaded.
- **Publish.** `make hf-publish` now runs `release_ordering.py publish`, which
  requires `make release-closure-check` to pass and then calls D095's
  command for the commit the index names. `--allow-stale` remains and skips
  the new check; it is no longer needed at a closed head. Four files that a
  publish run writes under `release/hf-v2.2/` (the plan, its rendering, the
  remote listing, the upload receipt) may change after the CI receipts
  without reopening the head, because they record what a remote said and are
  not what was validated; any other path does reopen it.
- **What holds on every branch.** `tests/test_release_ordering.py` (so `make
  validate`) and `make release-order-check`: each derived path is in exactly
  one layer and the three scripts agree on which paths are derived; both
  indexes and the cross-gzip receipt name one commit in the history of HEAD;
  a committed closure record does not claim more than it can; and no
  sentence on the README, the handoff, the cards, the reproduction guide or
  an index README says the folder is on the hub while no committed upload
  receipt says `uploaded`. The last is a pattern match over a short list of
  phrasings and proves nothing about other wordings.
- **Runbook.** `docs/RELEASE_ORDERING.md`: source, index, preflight,
  cross-gzip receipt, CI receipts, closure record, one commit each, then the
  publish. Whether this branch's own head was closed by it, and at which
  step it stopped if not, is in the lane's last commits and in
  `results/ci/`, not here.

What this does not show. `make hf-fresh` still reports the indexes stale at a
closed head, by the paths of the cross-gzip and CI layers; it answers D095's
question and was not changed. `make ci-receipt-check` reports the receipts
stale after a commit of publish-run files; only the new verdict reads that
commit as closed. The bundles of an index hold the tree of the source
commit, so they carry the receipts of the head before it and never the ones
that close it; the record lists those paths and cannot put them in the
bundles. The dry run reads public state at one moment: a remote can move
after it, and no command of the plan has been accepted by the real hub. The
order between layers is established by content checks, so two layers that do
not read each other (preflight and cross-gzip) can be committed in either
order without the script noticing. The claim check can be evaded by a
wording it does not list.

Reversal clause: delete `scripts/release_ordering.py`,
`tests/test_release_ordering.py`, `docs/RELEASE_ORDERING.md`, the
`release-order`, `release-order-check`, `release-close` and
`release-closure-check` targets and `results/ci/RELEASE_CLOSURE.*`, and
point `make hf-publish` back at `scripts/build_hf_artifacts.py publish`;
D079, D080, D089 and D095 are unaffected, and the head is again described by
D098's paragraph. If a later layer is added (a deposit receipt, a tag
record), it is added to the ordered list in a new entry, and every closure
record written before it is stale by construction.

## D108 (wave-5 lane `fresh-repro-single-receipt`) — the local receipt comes from one run in a fresh clone; three defects that run met (2026-12-01)

Post-freeze entry, written by the wave-5 integration from the lane's own
description (`docs/CI-COVERAGE.md`, "The local receipt comes from a fresh
clone"); the lane wrote none. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No number is stated here.

- **What it answers.** The wave-4 verifier's residuals 4 and 5: `make
  overlay-check` failed in a clone without `results/generated/`, and the
  local test run was green only as the union of two invocations.
- **What was added.** `scripts/fresh_clone_receipt.py` and the targets `make
  fresh-receipt` and `make fresh-receipt-check`: fetch HEAD with history into
  an empty directory, bootstrap there, run `scripts/ci_validate.py run` there
  once with a temporary directory of its own, and write the receipt and a
  record of the invocation (`results/ci/fresh_clone_run.json`) only when the
  clone's contents equal HEAD's outside `results/ci/`. `ci_validate.py run`
  gains `--tmpdir` and records it and `OMP_THREAD_LIMIT` in the receipt.
- **Three fixes.** `scripts/v3_overlay_harness.py generate --check` creates
  the ignored parent of its scratch pool. `dirty()` in
  `scripts/ci_validate.py` no longer reads the status through a helper that
  strips the first line's leading space; the old reading could only turn a
  receipt red, never green. The arXiv packager's default output leaves
  `/tmp`, which D106 also did; the integration kept D106's path and write,
  and the lane's test and sentence were changed to name it.
- **What no gate was changed to do.** `receipt_problems`, the tiers and their
  steps, and `make ci-receipt-check` are as they were. The fresh-clone record
  is checked by `tests/test_fresh_clone_receipt.py` only when one is
  committed.
- **What was not shown in the lane.** No fresh-clone run had finished when
  the lane was submitted, and its first hosted run failed on a test string
  that the privacy gate read as an address (fixed in the lane's last
  commit). Whether a fresh-clone receipt exists for the integrated head is
  said by the files under `results/ci/`, not here. The clone is fresh in its
  files, not in its machine: `uv`, `git`, TeX and the `uv` cache are the
  machine's, and the objects come from the local store.

Reversal clause: delete `scripts/fresh_clone_receipt.py`,
`tests/test_fresh_clone_receipt.py`, the two targets and the `--tmpdir`
option, and write the local receipt with `make ci-receipt` as D080 and D090
describe; the three fixes stand on their own and need not be reverted with
it. If a fresh-clone run and a working-tree run of one commit ever disagree,
the fresh-clone one is the receipt and the difference is a defect to record.

## D109 — wave-5 integration: ten lanes merged, entries renumbered (2026-12-01)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. The integration ran no episode and rescored none;
no registered point, interval, decision or status changes. Numbers are not
repeated here. Nothing was tagged, uploaded, deposited, submitted or opened as
a pull request. What was validated on the integrated tree, and what was not,
is in `docs/W5_INTEGRATION_REPORT.md` and in the files under `results/ci/`.

- **What was merged.** As merge commits on `hillclimb/w5-integrated-malha`,
  each from the wave-4 head (`ea90a709`), in this order: `ci-receipt-close`,
  `seed521-overlay-implementation`, `d097-framing-precision`,
  `adversarial-statutory-frame`, `fp-blinding-correction`,
  `preregv3-provenance-close`, `missing-cells-measurement`,
  `generated-builder-unification`, `hf-ordering-release`,
  `fresh-repro-single-receipt`. None was left out. Every lane had reported
  itself as not a checkpoint because the full test suite had not finished on
  its machine; the suite was run on the integrated tree instead.
- **Renumbering.** Eight lanes appended an entry numbered D099, one of them
  a second numbered D100, and two wrote none. None edited an earlier entry. By the D067 rule
  they are numbered in merge order: D099 seed521-overlay-implementation
  (unchanged), D100 d097-framing-precision, D101 adversarial-statutory-frame,
  D102 fp-blinding-correction, D103 preregv3-provenance-close, D104 and D105
  missing-cells-measurement, D106 generated-builder-unification, D107
  hf-ordering-release, D108 fresh-repro-single-receipt (entry written here).
  `ci-receipt-close` changes `results/ci/` only and has no entry; D090 is the
  procedure it carried out. The seed-521 lane keeps D099 because its
  protocol file carries the number, lists the hashes of the scripts and was
  committed before its report. For each other lane the number was changed in
  the files that lane added or changed, in one commit on top of the lane
  head before the merge. That includes the decision label inside generated
  records of D101 and D102; each generator's `--check` was run on the
  integrated tree afterwards, and a record whose check did not hold was
  rebuilt by its generator, not edited further.
- **Conflicts.** `docs/DECISIONS.md` (appends, kept in merge order).
  `Makefile` (target lists combined; `validate` keeps every gate).
  `scripts/package_arxiv.py`, where D106 and D108 fixed the same default:
  D106's is kept. Generated files that several lanes rebuilt were
  regenerated at the integrated head, not taken from a lane.
- **Two tests changed, neither loosened in what it holds.**
  `tests/test_framing_precision.py` (D100) requires that no digit is typed
  into two sentences of the paper; D101 adds a decision reference in
  parentheses to one of them, and the test now leaves a reference of that
  form out before it looks for digits, as it already did for hypothesis
  names. `tests/test_prereg_v3_proof.py` counted the entries whose heading
  contains the name of the lane `preregv3-provenance`; the D103 lane's name
  begins with the same letters, so the test now matches the name with its
  quotes. Both were found by the full run on the merged tree.
- **The D103 closure re-exported.** The closure resolves a file of the
  tagged history from the tree when the tree still holds the tagged bytes,
  and embeds it otherwise. D106 changes `tests/test_v22_runner.py`, which
  the D103 lane had resolved from the tree, so on the merged tree the
  closure passed only with git. `scripts/prereg_v3_closure.py export
  --write` was rerun from a repository that holds the tag (read-only there);
  it embeds that one file more and changes nothing else it derives. Any
  later change to a tracked file that the tagged history holds needs the
  same rerun, and `tests/test_prereg_v3_closure.py` fails until then.
- **The D106 writers audit, run to its end for the first time.** D106
  committed no report because its one run was stopped. Run on the merged
  tree, the audit ended with nothing differing after the last step and one
  undeclared transient divergence: `results/v22/SUMMARY.md` is written by
  `scripts/build_v22_paper.py` and is not the committed file until
  `scripts/build_v22_posthoc_digest.py`, some steps later, appends its
  section. That staging is the design of D072, not a second writer of the
  same content, so it is declared in the script's `STAGED` list with that
  reason, which is what the list is for; the audit's rule was not changed
  and the declaration is this entry's decision. The recorded observation
  was reclassified with `--reclassify` (no step rerun) and
  `results/v22/WRITERS.json` is committed. A rebuild stopped between those
  two steps still leaves a summary without its post hoc section; the
  declaration records that, it does not remove it. To withdraw the
  declaration, empty `STAGED` and either make one script write the file or
  accept a failing report.
- **Regenerated at the integrated head.** The decision-range macro and tag
  statement (D073), the PDFs, the arXiv manifest (D075), and then, in the
  order of D107, the release indexes, the paper preflight, the cross-gzip
  receipt and the CI receipts.
- **Wave-4 verifier findings.** Blocking 2 (the report pointed to a missing
  `results/ci/W4_CLOSING.md`): the file exists, from `ci-receipt-close`.
  Blocking 1 (`make ci-receipt-check` red at the integrated head): the D090
  procedure is repeated at this head after this entry is committed, so its
  outcome cannot be stated in a file the receipts cover; it is in
  `results/ci/W5_CLOSING.md`, which is committed with the receipts. If that
  file is absent or its verdict is no, the finding is open. Residuals 1 and
  2 are D100; 3 is D107; 4 and 5 are D108; 6 (the hosted frozen gate compares
  with the default snapshot, not the previous integrated head) is unchanged.
- **Not done.** The `prereg-v3` tag is not pushed (D103 states the owner
  waiver that would be needed). Nothing is on the Hugging Face hub. The
  seed-521 overlay (D099) composes a design and measures no agent. The D106
  writers audit is one run on one machine and is in no tier of the CI
  receipts.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. If a lane's entry is found to state more than its
artifacts show, the entry is corrected by a new dated entry, not edited.

## D110 (wave-6 lane `seed521-adoption-decision`) — POST HOC: a rule for the seed-521 draft is written before its build; retroactive use is rejected on principle; the lane's own build did NOT complete; the build run at integration returns defer for adoption under `src/` and retain for the design of record, and its anchor does not hold; nothing is adopted (2026-12-01)

Post-freeze entry, exploratory, continuing D084, D094 and D099. No frozen
file is edited: nothing under `src/`, no `PRE-REGISTRATION*.md`,
`CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no sealed result input. No
gate file or committed row is rewritten, no agent was run and no reported
number changes. Every reading is a field of `results/v3x_seed521/ADOPTION.json`,
written by `scripts/v3x_adoption.py build`; the artifact is cited instead of
the value. The note is `docs/V3X_SEED521_ADOPTION.md`. If the integration
renumbers this entry, the lane name in the heading is what the tests and the
artifact refer to.

D099 ended with "nothing is adopted" and no statement of what would change
that. This entry authorises one addition outside the frozen paths: a decision
procedure, its protocol, and the measurement it needs.

- **The rule came first.** `results/v3x_seed521/ADOPTION_PROTOCOL.json` names
  three questions, five design readings, three retroactive readings, four
  preconditions and the verdict each combination gives. It was committed
  before the build (`build` refuses otherwise) and hashes the code. It was
  written after D099's report and the report of the sibling lane
  `seed521-overlay-implementation` had been read, and it says so.
- **The verdicts**, as `decide()` returns them on the readings
  (`decision_by_rule`):
  - `retroactive_use`: reject (on principle; the rule returns this for any
    readings)
  - `src_adoption_now`: defer
  - `design_of_record`: retain
- **The artifact was built at integration, not by the lane.** The lane's
  full build was started and stopped before it finished, on a machine shared
  with many other jobs, and the lane committed no artifact and wrote
  "pending" for the two verdicts above. The wave-6 integration ran the
  unchanged `scripts/v3x_adoption.py build` at the lane's commit, twice, and
  committed `results/v3x_seed521/ADOPTION.json`; the two verdicts above are
  what `decide()` returned and replace the lane's "pending" (D120 records
  the edit). The protocol file and the script are the lane's, unchanged
  (`protocol.hashed_files_changed_since_the_protocol`).
- **The anchor does not hold, and that is reported, not explained away.**
  `retroactive_readings.X1_anchor` is false: the frozen generator's worlds,
  read by the frozen engine in this build, do not reproduce every committed
  clean row
  (`registered_pool_designs.*.frozen_generator_worlds.committed_rows_reproduced_by_the_frozen_engine`).
  By the rule written before the build, `retroactive_use.on_evidence` is
  therefore "not interpreted", and the rejection of retroactive use rests on
  D056 alone. The rule does not make the other two verdicts depend on the
  anchor; a reader should weigh `defer` and `retain` knowing the frozen side
  of the comparison is not shown to be the committed pool row for row. The
  cause of the unreproduced rows is not established here (D120 says what
  the integration looked at). `src_adoption_now` is deferred on the
  preconditions alone (`decision_by_rule.src_adoption_now.preconditions_unmet`);
  no design reading is false or unmeasured.
- **Retroactive use is rejected on two grounds kept apart.** On principle:
  D056 rejected re-gating a registered pool with an amended oracle, and
  stands. On evidence (`retroactive_readings`): the draft engine, reading the
  committed pools, moves committed floor rows
  (`committed_rows_census.*.clean_world_arm_rows_that_move`), in both
  directions (`worlds_where_draft_loss_is_lower`, `_higher`), and the
  committed agent rows received their pre-pass from the frozen engine
  (`agent_rows_whose_prepass_is_such_an_arm`), so they cannot be re-read at
  all. The frozen side of the comparison reproduces the committed clean rows
  (`X1_anchor`); without that the evidence ground would not be read.
- **Adoption under `src/` could not be "adopt" here**, and the protocol said
  so before the build: an owner's dated entry and a registration with fresh
  seeds are preconditions no lane supplies. What the build could decide was
  reject against defer, on the readings `evidence`.
- **What is new in the measurement.** D099 gated worlds of the class draw.
  Here the two registered designs (`results/v22/design/*.json`, seeds and
  class lists) are built by the frozen and by the draft generator and read by
  both engines (`registered_pool_designs`). This is a design check on spent
  seeds and confers nothing on 601–660 or 701–730.
- **The engine and the generator go together or not at all.**
  `INV-J150-I355` is silent on a world of the draft generator and is one
  unmatched finding on every world of the frozen one
  (`frozen_generator_worlds.malha_rules_under_the_draft_engine` against
  `draft_generator_worlds.…`). An adopting entry must rotate the pool with the
  engine and read old pools with their own source (D099 §5.4, now priced).
- **Seeds.** Nothing outside the ranges already spent was built
  (`seeds`). A later registration draws from none of them.

Not done, and not claimed:

- The fix. `src/` is as it was; `make validate` gates the frozen oracle; the
  status of seeds 601–660 and of every reported result is unchanged.
- `mild_scan`, `noisy_scan`, the external-transcript arms, any agent on a
  draft world, any recomputed contrast.
- The gate code for `src/` and the list of pinned tests: the sibling lane's
  subject, not in this branch; `make seed521-adoption-status` prints whether
  the tree holds them, and the rule does not count them.

Tests: `tests/test_v3x_seed521_adoption.py`. `make seed521-adoption-check`
rebuilds the artifact and fails on drift (minutes on an idle machine).

Reversal clause: if a clone does not rebuild the artifact (`build --check`),
the readings and the verdicts are withdrawn for that clone's platform. If a
design reading is rebuilt false, the verdicts are what `decide()` then
returns, stated by a new dated entry. If D056 is reversed by a dated entry,
`retroactive_use` is reopened for an analysis labelled exploratory. Removing
the script, the test, the note, the two files under `results/v3x_seed521/`
and the three Makefile targets restores the previous state; no registered
artifact depends on them.

## D111 (wave-6 lane `hosted-frozen-base-correction`) — the frozen gate reads its bases from a committed record whose last entry is the previous integrated head (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No result figure is stated here.
The commit ids below are read from `results/provenance/frozen_bases.json`,
which `scripts/frozen_base.py advance` wrote from the refs of the clone.

- **What it answers.** Residual 6 of the wave-4 verifier, repeated as item 3
  of the wave-5 verifier's not-blocking list: the hosted frozen gate compared
  with `origin/v22-exploratory-snapshot`, the default of
  `scripts/ci_validate.py`, at every integrated head, and never with the
  previous integrated head. Only the local receipt named another base, and
  only because the person running it passed one.
- **What the old gate showed, so that it is not undersold.** The snapshot is
  an ancestor of every integrated head, and a pass against it says the
  frozen files and the sealed inputs have the bytes they had there. That is
  the longer span, not a weaker one. What it did not do: name the head the
  wave started from; look at the commits in between; or rest on anything a
  receipt can be held to, since the base was a remote branch name resolved
  at run time.
- **The record.** `results/provenance/frozen_bases.json` lists the bases by
  commit id, oldest first: the snapshot, then the integrated head of each
  wave. The last entry is the previous integrated head. The file is outside
  `results/ci/`, so it is part of the content a receipt is about.
- **The gate.** `scripts/frozen_base.py gate` is now what `make frozen-gate`
  runs, and what the `frozen_gate` step of every tier runs when no base is
  passed. It requires, and skips nothing: (1) every listed commit present
  and an ancestor of HEAD; (2) the list a chain; (3) the frozen files and
  sealed inputs at HEAD identical to every listed commit, with no
  uncommitted change; (4) no commit after the previous integrated head that
  touches one of those paths, also when a later commit put the bytes back;
  (5) the record not stale, as far as the clone's refs can show. The paths
  are the two lists of `scripts/release_gate.py`, imported.
- **Coverage is added to, not exchanged.** The snapshot comparison still
  runs: it is entry 0. `BASE=<ref>` and `--frozen-base <ref>` add one base
  on top of the record; they no longer replace the default. An absent base
  was a skip with exit 0 in `release_gate.py frozen` unless `--require-base`
  was given; here it is a failure. `release_gate.py frozen` itself is
  unchanged and still tested.
- **The receipt.** `frozen_base` in a receipt keeps `ref` and `commit`, now
  the previous integrated head, and adds `role`, `source`, the SHA-256 of
  the record, the whole `chain`, and `also` when a base was passed.
  `tests/test_frozen_base.py` holds every committed receipt that is about
  the current tree to the record. Receipts written before this entry carry
  the two old keys and are about another tree.
- **Staleness, and its limit.** The gate fails when a ref named like an
  integrated head of a later wave is a proper ancestor of HEAD, or when the
  ref of the last listed wave has moved to another ancestor of HEAD. The ref
  of the branch being built is left out. The hosted jobs fetch every branch,
  so they see this. A fresh-clone run fetches one commit and no branch; it
  can show nothing about staleness, and the gate's last line says how many
  such refs it looked at. A record that is stale in a clone with no refs
  passes there.
- **What the next integration must do.** The first commit of a wave built on
  a new integrated head runs `uv run python scripts/frozen_base.py advance
  --ref origin/hillclimb/w<N>-integrated-malha`, which appends that head and
  never rewrites an entry. Until then the hosted gate is red on every
  branch built on it. That is intended: a red step names the command.
- **Not changed.** `results/ci/closing_record.py` renders the wave-4 and
  wave-5 records, whose sentence about the hosted base describes those
  receipts and stays. A wave-6 record should read the base from its
  receipts' `frozen_base`. The receipts under `results/ci/` at the commit
  that adds this entry are the wave-5 ones and are stale against it, as
  after any change outside `results/ci/`; which receipts this lane fetched
  is said by the files there, not here.

Reversal clause: restore `DEFAULT_FROZEN_BASE` in `scripts/ci_validate.py`
and `scripts/fresh_clone_receipt.py`, the old `frozen-gate` recipe and
`FROZEN_BASE` default in the `Makefile`, and delete `scripts/frozen_base.py`,
`tests/test_frozen_base.py` and the record. If the staleness rule blocks work
it should not, relax rule 5 to a warning by a dated entry and keep rules 1 to
4. If an entry of the record is found to name a commit that was not the
pushed integrated head of its wave, it is corrected by a new dated entry and
a new file, not by editing the entry in place.

## D112 (wave-6 lane `w4-w5-receipt-archival-semantics`) — the closing receipts of an earlier wave are archived against their own commit; a record's verdict is labelled as a fact about that commit (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; the
generated files named below carry them.

- **What could be misread.** `results/ci/` held two kinds of file with nothing
  to tell them apart. (a) `W4_CLOSING.md` says "no". The reason is that the
  local receipt of the wave-4 head was never written; a reader can take it for
  a failed run, and the record's own sentences still read as if that run were
  pending. (b) `W5_CLOSING.md` says "yes" and was rendered against HEAD. At
  any later head that changes a file outside `results/ci/`,
  `closing_record.py --check` would report it stale and a re-rendering would
  say "no", although nothing about the wave-5 head had changed. (c) Each
  `github_observation.json` lists every run the repository had, lane branches
  included, beside the runs of the integrated head. (d) The run that the last
  wave-5 push started was observed by the wave-5 verifier and was in no
  committed file.
- **What changes.** The five wave-5 files are copied, unchanged, to
  `results/ci/w5/`. `results/ci/closing_record.py` renders the wave-5 record
  from those copies against the commit the receipts were run on, as it
  already did for wave 4, and refuses to write a record whose reference is a
  commit; `--check` is unchanged. `results/ci/receipt_index.py` writes
  `results/ci/INDEX.json`, `results/ci/README.md` and one `README.md` per
  wave directory. Each value in them is recomputed from the archived files
  and from git, the index does not depend on HEAD, and each archived file is
  compared with the blob of the commit it was last in the slot at.
- **The labels.** Three states, defined in the index: `closed`,
  `not_closed_receipt_absent`, `not_closed_receipt_not_green`. Wave 4 is the
  second: its "no" stays "no", is stated to be an absence and neither a
  failure nor a pass, and is stated to be final, because a receipt written
  now would not be a run of that time. Wave 5 is the first, for the contents
  of its own commit only.
- **The run on the pushed wave-5 head.** Read once through the GitHub REST
  API by commit id and stored in `results/ci/w5/final_push_observation.json`,
  with the two receipts that run uploaded, byte for byte, under
  `results/ci/w5/final_push/`. It is reported beside the record and is not
  one of the receipts the record was rendered from.
- **What is not changed.** `W4_CLOSING.md`, `W5_CLOSING.md`, every file under
  `results/ci/w4/`, the top-level receipts, `scripts/ci_validate.py`, the
  workflow, and every gate. The first commit of this lane changes
  `results/ci/` only, so the three receipts stay current at it;
  `results/ci/RELEASE_CLOSURE.json` lists the files of `results/ci/` and is
  therefore about another tree from that commit on, until `make
  release-close` is run again at a closed head (D107). The second commit adds
  `tests/test_receipt_archive.py`, two `make` targets, a section of
  `docs/CI-COVERAGE.md` and this entry, after which the slot is stale like at
  any commit that changes the tree. Because this entry is the last of the log, the
  second commit also carries the rebuilt `paper/tables/provenance_macros.tex` and
  `results/provenance/tag_statement.json` (`scripts/provenance_consistency.py
  build`). `paper/arxiv/MANIFEST.json` and `paper/arxiv/PREFLIGHT.json` were not
  rebuilt in this lane (the TeX build did not finish on the shared machine), so
  `tests/test_arxiv_package.py` and `tests/test_paper_preflight.py` report them
  stale until `make arxiv-package` and `make paper-preflight` are run.
- **Limits.** The index shows what the archived files say; it reruns nothing.
  The observation of the pushed head is one reading of the API at the time
  the file names. The commit ids in the two scripts are typed and are checked
  against the receipts and the blobs, which a clone without those commits
  cannot do; there the index reports the wave as unverifiable and claims
  nothing. A later wave has to add itself to both scripts; nothing forces
  that except the rule written in `results/ci/README.md`.

Reversal clause: delete `results/ci/receipt_index.py`, `INDEX.json`, the
three READMEs, `results/ci/w5/`, the test file and the two targets, and
restore the `WAVES` entry of `closing_record.py` to the top-level directory
and `HEAD`. The two records and the wave-4 files are untouched by this entry
and need no restoring.

## D113 (wave-6 lane `hf-fresh-release-order-consolidation`) — `make release-order` is the verdict; `make hf-fresh` is derived from it and cannot contradict it; `--allow-stale` cannot reach an upload (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here. Nothing was
tagged, deposited, submitted or opened as a pull request, and **nothing was
uploaded**: the machine this was written on holds no Hugging Face credential,
and the commands below now print that each time they run.

Context. The wave-5 verifier's first non-blocking item: at the integrated
head `make hf-fresh` exits non-zero and prints `STALE` while
`make release-order` prints `CLOSED`. D107 left that standing on purpose and
said so. Both answers were correct for their questions, but a reader who runs
the older command first is told the release indexes are stale at a head where
they are not, and the remedy the older command's publish path printed was
`--allow-stale`, a flag that asks nothing about HEAD. D098 declined to make
`hf-fresh` "overlook" the receipts because nothing then checked them. D107
added the command that does. What was still missing is which of the two
decides, stated in the commands themselves.

- **Authority.** `make release-order` is the verdict for a release head, and
  the only one. `make release-closure-check` adds that the committed record
  is about HEAD. `make hf-fresh` answers a smaller question, and
  `make hf-publish` exiting 3 is a closed head on a machine without a
  credential, not a failed head. The table is in `docs/RELEASE_ORDERING.md`,
  "Which command decides what".
- **`make hf-fresh`.** It now runs `scripts/release_ordering.py fresh`, which
  is computed from the same reading of the tree as the verdict. `STALE`: a
  source path changed since the commit the indexes name (exactly the
  verdict's `stale`), or the preflight does not quote that commit. `BROKEN`:
  exactly the verdict's `broken`. `CURRENT` otherwise. Paths of the layers
  committed after the index (cross-gzip receipt, CI receipts) are listed and
  not counted, and the command says that it does not check them. It prints
  the verdict and its next command under its own answer.
- **D095's first reading is kept, and named.** HEAD is the indexes' commit
  plus `release/` and the preflight, nothing else. `freshness` in
  `scripts/build_hf_artifacts.py` is not edited and still computes it; the
  new command prints it beside its answer with the later-layer paths it
  counts, says it is false at every closed head and is not a verdict, and
  `HF_FRESH_FLAGS=--strict` exits by it. An assertion in the command fails if
  the first reading ever differs from "no source path and no later-layer
  path changed".
- **`--allow-stale`.** `scripts/release_ordering.py publish --allow-stale` is
  refused without `--dry-run`. With it, the command rehearses the publish of
  the commit the index names and stops before the upload. A credential on the
  machine changes none of this.
- **Credential.** `status`, `fresh` and `publish` print whether
  `release/hf-v2.2/UPLOAD_RECEIPT.json` is committed and says `uploaded`,
  and whether a credential is present, by the name of its source. The token
  is never read.
- **Negative controls** (`tests/test_release_ordering.py`). A change to any of
  five kinds of source path after closure makes `fresh` stale whatever the
  receipts say. A red CI receipt and a rewritten cross-gzip note leave
  `fresh` current, the verdict open and the publish check failing. A
  preflight about another commit is stale. Indexes that disagree or name a
  foreign commit are broken. A token-shaped value in the environment appears
  in no output, does not open the publish gate on a head that is not closed,
  and is not read as an upload. No Makefile target or workflow runs
  `build_hf_artifacts.py fresh`, `build_hf_artifacts.py publish` or
  `--execute`. Six one-line mutations of the new code (count the later layers
  again; ignore source changes; ignore the preflight; let `--allow-stale`
  upload; let a credential open the gate; drop the absent-credential wording)
  each fail at least one of these tests; the mutation run is not committed
  as a file and is reproducible only by making the edits.
- **One assertion of an existing test was changed.**
  `test_makefile_publishes_through_the_closure_check_and_validate_is_untouched`
  required the `hf-fresh` recipe to call `build_hf_artifacts.py fresh`; it
  now requires `release_ordering.py fresh` and no call of the builder. The
  line above it in the walk test, which requires D095's first reading to say
  no at a closed head, is unchanged and still passes.

What this does not show or do. `scripts/build_hf_artifacts.py` is not edited:
its `fresh` and `publish` subcommands keep D095's wording, including the
sentence that suggests `--allow-stale`, and a person who runs
`build_hf_artifacts.py publish --allow-stale` by hand with a token bypasses
the closure check. That file is one of the builders whose hash the D089
receipt names, so editing it is a source change that needs step 3 of D107's
order rerun; it was left for a head that is being re-closed anyway. `fresh`
exiting 0 says nothing about the cross-gzip receipt or the CI receipts; only
the printed verdict does. This branch's own head is `stale` under both
commands, as any branch that changes a source file is; closing it is the
integration's D107 run. The committed layer files (the upload plan's
rendering under `release/hf-v2.2/`, `results/ci/W5_CLOSING.md`) still carry
the wording of the head they were written at. No command of the plan has
been accepted by the real hub.

Reversal clause: point the `hf-fresh` target back at
`scripts/build_hf_artifacts.py fresh --index $(HF_INDEX) --release-index
release/$(GH_INDEX_LABEL)`, delete `fresh`, `publication` and their
renderers from `scripts/release_ordering.py`, remove the `--dry-run`
requirement on `--allow-stale`, restore the one changed assertion, and
delete the D113 tests and the "Which command decides what" section. D095 and
D107 are then as written. If an upload is ever made from a head this entry
would refuse, the upload receipt and this entry disagree, and the receipt is
what happened.

## D114 (wave-6 lane `hf-offline-release-proof`) — what is shown about the Hugging Face release without a credential; three holes in the stale-state checks, two closed and two rows left open (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; counts,
hashes and observations are in `results/release/hf_offline_proof.json` and
its rendering `docs/HF_OFFLINE_PROOF.md`. Nothing was tagged, deposited,
submitted or opened as a pull request, and **nothing was uploaded**: this
machine holds no Hugging Face credential, and no command added here can
upload.

Context. D079, D089, D095 and D107 leave the release one credential away
from the hub. Their checks are the builder's own (`verify` reads the folder
with the code that wrote it), the upload path is tested against a stand-in
that replaces `remote_state` whole, and no committed file lists which stale
states the path survives and which it does not.

- **`scripts/hf_offline_proof.py`.** `compare` classifies two folders, or a
  folder and an index, as identical, gzip-only or different in content, with
  exit codes. `audit` checks a folder with `sha256sum`, `gzip -t` and the tar
  members read back and compared blob by blob with `git ls-tree` of the
  source commit; it calls neither `verify`. `measure` builds the folder of
  the index's commit a second time from another clone under another umask,
  time zone, locale and hash seed, audits both, replays the committed
  `REMOTE_STATE.json` through the unchanged `remote_state` and `upload` in a
  child process under an audit hook with a marked token in the environment,
  and runs the attack rows. `check` re-derives every verdict and fails when
  a builder script changed.
- **Attack rows.** Each row is a stale local, index or remote state on a
  fixture repository with fixed commits, a hub modelled at the HTTP layer
  (so the builder's listing and pagination code runs) and a stand-in CLI.
  A row states its class before it runs: `control`, `caught_before_write`,
  `caught_after_write`, `not_caught`. The test suite runs the rows again and
  requires them to equal the committed ones.
- **Found and closed (in `scripts/release_ordering.py`, which is not a
  builder of D089).** Before this entry the three rows
  `offline_plan_as_observation`, `remote_state_of_another_observation` and
  `stale_upload_receipt` were observed as not caught: a plan written with
  `--offline` has no blocker because it read nothing, and closed the index
  layer; it leaves the `REMOTE_STATE.json` of an older observation beside
  it, which nothing compared with the plan; and any `UPLOAD_RECEIPT.json`
  with `uploaded: true`, also one left from an earlier index, switched the
  prose claim check off. Now the index layer refuses a plan that read no
  remote and a `REMOTE_STATE.json` whose head is not the plan's, and a
  receipt backs a published sentence only if it names the committed
  `MANIFEST.json`. One assertion of
  `test_prose_cannot_say_the_folder_is_published_without_an_upload_receipt`
  changed with it: a receipt that names no manifest no longer silences the
  check. That is a tightening.
- **Found and left open.** `stale_v21_tag`: a `v2.1` tag that is not at the
  present remote head is taken as the freeze of that head. `truncated_listing`:
  a listing cut short without a `Link` header is taken as complete. Both
  are in `scripts/build_hf_artifacts.py`, whose hash the D089 receipt and
  the committed index are tied to; changing it reopens the whole order of
  D107 for a check that an operator can make by reading two fields. The
  rows stay in the receipt as `not_caught`, `check` fails if they are
  dropped, and the note gives the two operator checks.
- **Targets.** `make hf-offline-proof` (measure), `make
  hf-offline-proof-check` (check, with the rows run again). Neither is in
  `make validate`; the rows and the receipt check are in the test suite.
- **Layer.** The receipt is a source path, not a layer of D107. It names the
  commit whose folder was measured and the hashes of four scripts, and its
  check compares those hashes only, so a later index does not make it
  stale; a change to one of the four scripts does, and is a source change
  like any other.

What this does not show. The hub is a model and the CLI a stand-in: no row
says what the real hub answers or what the pinned CLI sends. The page size,
the LFS rule and the failure modes of the model are assumptions. The audit
hook sees this process, not its children. The package section is one
measurement on one machine at the commit the index named then; the reference
folder was the one built earlier in the same session by the same command and
kept (`measure --reuse`), and it is audited against git and compared with
the second build in the run itself. The attack list covers the states it
names. `make hf-fresh` and `make release-order` are stale at this head, as
at any head with a source change, until the order of D107 is walked again.

Reversal clause: delete `scripts/hf_offline_proof.py`,
`tests/test_hf_offline_proof.py`, `results/release/hf_offline_proof.json`,
`docs/HF_OFFLINE_PROOF.md` and the two targets; revert the three checks in
`scripts/release_ordering.py` and the test lines that go with them. D079,
D089, D095 and D107 are unaffected. If the two open rows are closed in the
builder, their class changes in a new entry and the D089 receipt and the
indexes are redone in the order of D107.

## D115 (wave-6 lane `writer-atomicity-staged-close`) — `results/v22/SUMMARY.md` has one writer; the `STAGED` declaration of D109 is withdrawn; generated text is put in place whole (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No committed table, figure,
macro, digest, README block or summary changed by a byte: the two scripts
this entry changes were run on this tree and left it as it was. The audit
itself did not finish on this lane (below), so `results/v22/WRITERS.json`
is still the report of D109 and no longer agrees with the emptied list.
Numbers are not repeated here.

- **What was open.** D109 declared `results/v22/SUMMARY.md` in the `STAGED`
  list of `scripts/audit_v22_writers.py`: `scripts/build_v22_paper.py` wrote
  the file without the D072 section and `scripts/build_v22_posthoc_digest.py`,
  several steps later, read it back and appended the section. A rebuild
  stopped between the two left, under the tracked name, a summary that was
  complete in form and lacked the post hoc checks. D109 said the declaration
  recorded that and did not remove it, and named the way out: empty the list
  and make one script write the file. The wave-5 verifier listed it as its
  non-blocking item 2.
- **The rule now.** `scripts/build_v22_posthoc_digest.py` is the one writer of
  the summary. `scripts/build_v22_paper.py` still renders the registered
  part, so a build that cannot render it stops at the same step as before,
  but it writes no summary; it exposes the text as `registered_summary`.
  The digest calls that function, puts its own section after it, and writes
  the whole file. It no longer reads the summary on disk, so a missing,
  empty, short or edited summary does not survive the step; before, whatever
  stood ahead of the section's heading was kept. `STAGED` is empty. Between
  the paper step and the digest step the tree now holds the summary of the
  last complete build, not a new file without a section.
- **Writes.** `scripts/atomic_write.py` (new, standard library only) writes
  the new bytes to a sibling file, flushes it, and renames it over the
  target. Both scripts now build every text output in memory and hand the
  set to its `commit`: every file is complete next to its target before the
  first target is replaced. The digest used to write its JSON, its tables
  and the summary before it rendered the README block, so an error there
  left the earlier files new and the README old; now an error leaves all of
  them as they were.
- **What this does not give.** It is not one transaction over several
  files. The second phase is one rename per file; a process killed inside
  that loop leaves the first files new and the others old, each of them
  whole, and a rerun completes the set. A process killed outright can leave
  a `.<name>.<random>.part` sibling, which git does not ignore, so
  `scripts/repro_check.sh` reports it. The two figures of the paper builder
  are still written by matplotlib directly, after the tables. The other
  steps of `scripts/rebuild_v22.sh` still use `write_text`: a kill in the
  middle of one of their writes can leave a short file, and the audit, which
  looks at the tree after each step and not during it, does not see that.
  Only the two scripts named here were changed. Staleness between steps is
  also unchanged and is not a defect of a writer: after a step whose inputs
  moved, every file a later step writes is the previous build's until that
  step runs.
- **The audit: stopped in the lane, run to its end at integration.**
  `make writers-audit` was started on the lane's tree, once, on a machine
  shared with the other lanes, and was stopped by the lane's time limit
  while still in the early steps of the rebuild; the lane wrote no report
  and its head failed `make writers-check` and the tests that compare the
  committed report with the `STAGED` list. The wave-6 integration ran
  `make writers-audit` to its end on the merged tree, once, and committed
  `results/v22/WRITERS.json` (D120): `verdict`, `staged_files_declared`,
  `files_with_more_than_one_writing_script` and
  `differs_from_committed_after_last_step` in that file are the result.
  `--reclassify` was not used: it reuses the step records of the old run,
  in which the paper builder still wrote the summary. The audit's rule and
  its code are unchanged apart from the emptied list. One run on one
  machine.
- **Tests.** `tests/test_writer_atomicity.py` (new). On `atomic_write`: a
  failed write of any one of several files changes none of them and leaves
  no sibling; an interruption between renames leaves every file whole and a
  rerun finishes; a writer killed with SIGKILL at several moments never
  leaves a short target. On the two scripts: the paper builder, run on the
  committed artifacts with its commit captured, hands over the tables and
  the cost summary and no summary; the digest's outputs equal the committed
  files; run in a scratch root where the summary is absent, empty, the
  registered part alone (the state D109 declared), edited, or carries the
  section twice, the digest writes the committed summary; a digest that
  cannot render its last output changes no file. On the audit: the committed
  observation with the D109 pattern put back fails with the list empty, and
  the D109 declaration applied to the real observation fails as stale; two
  toy rebuilds run by the real audit, the old two-step layout and the new
  one, fail and pass. No existing test was changed, removed or loosened.
- **Regenerated because this entry moves the last decision number.** The
  decision-range macro and the tag statement (D073), both PDFs (pdfLaTeX),
  the arXiv manifest (`scripts/verify_arxiv_package.py`) and the preflight
  report (`scripts/paper_preflight.py`), in that order. Nothing else in the
  paper changed.
- **Not done here.** The release indexes, the cross-gzip receipt, the
  release closure record and the CI receipts describe the wave-5 head and
  were not rebuilt; by D107 they are rebuilt once, at the integrated head,
  and the preflight report says which paper files differ from the commit
  the indexes were built from. The integration also renumbers this entry by
  the D067 rule, which repeats the regeneration above. The full test suite
  and `make repro-v22` were not run on this lane, on a machine shared with
  the other lanes; the two rebuild steps changed here, the audit, and the
  tests named in the lane report were.

Reversal clause: restore the `write_text` of the summary in
`scripts/build_v22_paper.py` and the read-and-append in the digest, put the
D109 entry back into `STAGED`, and rerun `make writers-audit`; the committed
summary does not change either way. `scripts/atomic_write.py` can be kept or
withdrawn independently: replacing `commit(files)` by a loop of `write_text`
gives the same bytes. If a later audit run shows a file differing after a
step, the report fails and this entry's claim about the summary is
withdrawn by a new dated entry, not by a declaration.

## D116 (wave-6 lane `fp-blind-review-protocol-close`) — POST HOC: the machine side of the false-positive blind review is closed: issued files pinned, one handout and one checkable packet per person, a dry run of every step on placeholder codes, a closure record; still no human verdict (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. Every issued file of the audit (D064 sheets, key and population, D071
evidence and evidence sheets, D082 checklists and practice set, D092 live
record, D102 blind view) is byte-identical to before; this entry pins them.
No episode was run or rescored and no reported number changes. Numbers are
not repeated here; each bullet names the artifact that holds them.

- **What was open.** D064 to D102 built the pieces of a hand review and
  tested each alone. Four things were held by no program: which bytes a
  review is about; whether the packet a rater read is the packet; whether the
  steps connect end to end; and when a review is finished. The reviewer guide
  also told a rater to run the estimator on finishing a sheet, which prints
  results by experimental cell before the rater has said which origin they
  believed each claim had (D092).
- **Pin.** `results/v22/fp_audit/protocol/ISSUED_PIN.json`, by
  `scripts/fp_protocol.py`: SHA-256 and git blob id of each issued file and
  one hash per directory of evidence sheets, taken at the wave-5 integrated
  head. The build fails when an issued file differs and does not rewrite the
  entry; `--reissue D### --reason` moves it and keeps the replaced pin under
  `history`. The key and the population are hashed as bytes and not parsed.
- **Handouts.** One generated page per person (first rater, second rater,
  adjudicator, coordinator) with that person's steps in order and what they
  must not do. Fixed here: a rater does not run the estimator or the two
  blinding reports, and does not reread the audit report, between the first
  verdict and the closure. `docs/FP_AUDIT_REVIEWER.md` no longer tells a
  rater to run the estimator, and points to the lock for reconciliation.
- **Packets.** `fp_protocol.py packet --role first|second` writes the D102
  blind packet for that rater's sheet with the handout; the second rater's
  holds the reliability items only. What a packet must contain is computed
  from committed files (a page is the evidence sheet in the blind view,
  rendered by the D071 packet writer; an image's hash is the one the evidence
  recorded), so `packet-verify` checks a local packet without a world.
  `PROTOCOL_MANIFEST.json` holds one digest per role and, as D102 requires,
  no per-page hash.
- **Dry run.** `fp_protocol.py dry-run` takes two placeholder raters through
  the review loop, attestation, origin guess, intake check, lock, worksheet,
  reconciliation check, closure and the estimator, in a temporary directory,
  and makes the attempts each gate must refuse.
  `results/v22/fp_audit/protocol/DRY_RUN.json` and `.md` list the stages and
  the refusals. The placeholder codes and guesses are a hash of a fixed
  string, the rater id and the item id; the claim is not an input. The record
  holds no code, tally of codes, agreement statistic, estimate or guess, and
  a test checks that. The placeholder attestation states in its own text that
  a program produced it, which the checker reports as a disclosure.
- **Checker.** `scripts/check_v22_fp_verdicts.py` gains one error: a sheet
  whose id starts with `dryrun_` or `fixture_` in the repository's verdict
  directory. In any other directory such a sheet is checked as before, which
  the dry run and the existing tests need.
- **Closure.** `fp_protocol.py close --a <id> [--b <id2>]` rechecks the pin,
  the intake check, the lock, the guess files and the reconciliation check,
  refuses an attestation dated before the last verdict, and writes one record
  beside the lock: the hash of every file of the review, the protocol hash,
  each rater's disclosures, and how many judged rows have no session event.
  It is never rewritten. A single rater closes without a lock, must have
  guessed, and the record says there is no agreement statistic.
- **Order.** `fp_protocol.py verify` reports `not_started`, `in_progress` or
  `closed`, and fails when a file changed after its closure, when a dry-run
  or fixture file is in the repository, or when the committed `fp_audit.json`
  holds verdicts of a rater no closure covers. The estimator itself is not
  changed.
- **What this is not.** No verdict and no guess was entered by a person, and
  none is committed from a program: `verdicts/`, `reconciliation/` and
  `blinding/` hold no reviewer file, `fp_audit.json` says `not_done`, and
  `verify` says `not_started`. The dry run is not a rehearsal by a reviewer
  and is evidence of nothing about a claim, an arm or the instrument in a
  person's hands.
- **Not done.** No world was regenerated in this lane, so no role packet was
  built with real scan images; the packet tests use stand-in image files and
  check that only those differ. The D092 live record is unchanged and is
  still one run on one machine. `scripts/rebuild_v22.sh` does not run
  `fp_protocol.py`; `make fp-protocol-check` and `make fp-dry-run` do, and
  `tests/test_v22_fp_protocol.py` checks the committed files, so the D106
  writers audit is unaffected.
- **Limits.** The pin, the packet digest, the lock and the closure are
  hashes: they show bytes changed, not what a person read or whether two
  people kept apart before the lock. A rater can still run the estimator;
  `verify` only keeps an estimate with unclosed verdicts out of a commit
  that passes it. The protocol hash covers the three audit pages under
  `docs/`, so an edit to one makes the protocol files stale until
  `make fp-protocol` is rerun.

Reversal clause: delete `scripts/fp_protocol.py`,
`results/v22/fp_audit/protocol/`, `tests/test_v22_fp_protocol.py`, the five
Makefile targets, the section and table row added to
`docs/FP_AUDIT_INSTRUMENT.md`, the paragraphs added to
`docs/FP_AUDIT_REVIEWER.md` and to the two READMEs under
`results/v22/fp_audit/`, and the `REHEARSAL_PREFIXES` error of the checker.
D064 to D102 are then as they were. If an issued file must change after a
reviewer has started, the pin is reissued under a new entry, the sheets filed
under the old pin are named there, and a closure states the pin it was closed
under. If a handout must change after a reviewer has started, the protocol
hash changes and the closure records which one applied. A closure written
under this entry is never edited; a correction is a new record beside it and
a new entry.

## D117 (wave-6 lane `preregv3-owner-action-package`) — POST HOC: the owner's decision about the unpushed `prereg-v3` tag gets one generated page, a decision file only a person can complete, and preflight and postflight checks that read the remote; nothing is pushed and nothing is decided (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, no history was rewritten, no date was set by hand, no
owner decision was written, and nothing was sent to a timestamping service,
a deposit or a venue.** Counts and hashes are in the generated files named
below, not here.

- **What D103 left open.** D103 derived the push verdict
  `owner_waiver_required` and left the push to the owner. Three things were
  missing for that to be an auditable act. The evidence was in five files
  and a runbook with no single hash list over them. Nothing recorded the
  owner's choice in a form a gate could read, so a tag appearing on the
  remote could not be told apart from an accident, and declining had no
  record at all. And the runbook's "check first" and "after any step" were
  prose: nothing checked, at the time of a push, that the remote had no tag
  of that name, that the repository pushed from held the recorded object and
  not one made later, or that the files with gate findings were still public
  elsewhere, which is the condition the verdict rests on.
- **One package.** `scripts/prereg_v3_owner_package.py build --write` writes
  `results/provenance/prereg_v3_owner_package.json` and the page
  `docs/PREREG_V3_OWNER_PACKAGE.md`. Both are recomputed from the tree with
  the standard library, without git and without a network. They hold the
  recorded identifiers, the evidence level as the D083 proof recomputes it,
  the verdict as re-derived from the D103 closure, a SHA-256 list over the
  evidence files with the hash of the list itself, and a digest over the tag
  object, the verdict and the findings. `bundle` writes those files into one
  tar file with the list, and verifies such a file against the package. The
  two files the privacy gate refuses to track are not in it.
- **The choices, and what none of them does.** Three are named: push the
  recorded object (available under the verdict in force only with the
  owner's acceptance of the findings), decline and keep the limitation, and
  a present-day attestation under another name, which goes with either. For
  each the package says what it adds, what it does not add, what it
  discloses and whether it can be undone. The evidence level is the same
  after every one of them, because the proof does not depend on a remote.
  The page lists what must not be done. It repeats the runbook's list and
  adds two ways of forcing a cleaner verdict: rewriting the tagged commits,
  and deleting the public ref that holds the files with findings.
- **The limitation on order in time is stated in the package and is not
  reduced by it.** The package lists every time it has with the clock that
  wrote it. All but one are the authors' machine. The one that is the
  hosting service's (D093) names a commit that also carries measurement
  files, so no clock other than the authors' is earlier than the
  measurements; the package carries that count. A push made now would
  add the day the remote receives the tag. That the registration preceded
  the pools remains the authors' statement, and the D083 wording gate is run
  over the new page as well.
- **A decision only a person can complete.** `decision-template` prints
  `results/provenance/prereg_v3_owner_decision.json` with the findings
  digest, the findings by rule and file, and a sentence of acceptance (or of
  declining) built from the closure. The name and the date are left empty,
  and a file with either empty is not valid. A decision is also not valid
  when the closure has changed since it was printed, when its sentence was
  altered, or when it does not fit the verdict. **No decision file is in
  the tree, and this lane did not write one.**
- **Preflight and postflight.** `preflight` reruns the proof and closure
  gates, reads the remote's refs, rebuilds the tag in a scratch directory
  and compares its bytes with the recorded object, checks that the files
  with findings are still reachable from the public ref the closure names,
  and requires a valid decision to push. It prints the owner's command only
  on go. `postflight` reads the remote again: the tag is absent, or is the
  recorded object and peels to the recorded commit, or is another object
  under the name; the earlier registration tags are where the tag audit saw
  them; with the snapshot preflight wrote, no other ref was deleted or moved
  other than by a fast-forward; and when the tag is there, it is fetched
  into a scratch repository and compared byte for byte. The script has no
  command that pushes, makes a tag, or writes a ref outside a scratch
  directory, and a test reads its source for that.
- **Both were run once against the public remote, and the result is the
  expected negative one.** `results/provenance/prereg_v3_owner_preflight.json`:
  every check passes except the owner decision, so the verdict is no-go and
  no push command was printed. `results/provenance/prereg_v3_owner_postflight.json`:
  the tag is not on the remote and no ref of the snapshot had changed. The
  open item is therefore unchanged in substance: the tag is unpushed, and
  the status the package derives is `awaiting_owner_decision`.
- **The push path was exercised on disk only.** `tests/test_prereg_v3_owner_package.py`
  runs the whole sequence against a scratch bare repository in a temporary
  directory, with a decision file marked as a test fixture and kept outside
  the tree: no-go without a decision, go with one, the push by the test,
  postflight reading the recorded object back. It also makes a tag today
  under the registered name on the recorded commit with the recorded time
  set by hand, and checks that preflight refuses it.
- **Gate.** `scripts/prereg_v3_owner_package.py check` is added to
  `make provenance-gate`. It fails on a stale package or page, a missing
  evidence file, an invalid decision file, an observation whose verdict is
  not what its checks give, a tag reported on the remote (by the tag audit
  or by the postflight observation) without a valid decision to push, and a
  tag of that name on the remote that is not the recorded object.
- **Limits.** A program cannot tell who wrote the decision file or who ran
  a push; the file binds a name to the findings and the commit that adds it
  is the owner's. The observations are one reading of the remote by one
  machine, stamped with that machine's clock; they are not evidence about
  the registration and they go stale with the next push of any branch,
  which is why only a digest of the ref list and the tags are stored.
  `check` runs offline and so does not see the remote: a tag pushed without
  running postflight is seen by the next tag audit, not by this gate.
  Whether a moved branch was a fast-forward is decided from the commits the
  checking clone holds. The package list leaves out the runbook, the tag
  statement and the gate scanners and says why; a change to an evidence
  file makes the package stale by design, and it is rebuilt with one
  command. The decision-range macro and tag statement (D073) were
  regenerated for this entry; the PDFs and the arXiv manifest were not
  rebuilt on this lane.

Reversal clause: to withdraw the package, delete
`scripts/prereg_v3_owner_package.py`, its test, the three files
`results/provenance/prereg_v3_owner_package.json`,
`results/provenance/prereg_v3_owner_preflight.json` and
`results/provenance/prereg_v3_owner_postflight.json`,
`docs/PREREG_V3_OWNER_PACKAGE.md`, the `Makefile` lines, the paragraph that
names this entry in `docs/PREREG_V3_TAG_RUNBOOK.md` and the bullet and table
row in `docs/PROVENANCE.md`; D083, D093 and D103 are untouched by that. Keep
this entry in every case. If the owner pushes or declines, the decision file
is committed by the owner and reported in a new entry that says what the
package's own list asks for; this entry is not edited to say it.

## D118 (wave-6 lane `frontier-missing-cells-resumable`) — POST HOC: no open cell was advanced, because the provider's weekly usage window is still closed; the guard now reads and records what the provider says about its window, asks before any pool is built, and hashes trajectories (2026-12-01)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited and no file under `results/v22/glm_agent_shards`,
`results/v22/frontier_shards` or `results/v22/vlm_ocr_shards` is written. No
episode row, transcript or usage row was added anywhere, so no count, score,
contrast, registered reading, table, macro or sentence of the paper or the
README changes. Numbers are not repeated here; they are in the generated
files named below.

- **What was asked of the provider, with the credential already present in
  the environment** (never printed or written). Two invocations of
  `scripts/v22_missing_cells.py window --probe`, each sending one 1-token
  request per model: the first for the two `deepseek` frontier cells, from the
  working tree of the commit that added the command; the second for every
  open cell, from that commit with a clean tree, which also asked the model
  route of the legacy-pool hybrid cell. Every request was refused with HTTP
  429 and a message naming the weekly usage limit of the subscription. The
  three `window_probe` rows are in
  `results/v22/missing_cells/run_journal.jsonl`: status, kind of refusal,
  the window named and the stated time to reset. The response bodies were not
  stored; they embed the account's workspace identifier.
- **Consequence, stated as it is.** The lane's task was to advance the
  incomplete frontier cells. It advanced none. `agent_v2_ledger+deepseek`
  and `agent_v2_sql+deepseek` stand exactly where D105 left them, and
  `docs/V22_MISSING_CELLS_FRONTIER.md` still draws no reading. The weekly
  limit is one allowance for both model routes that were asked, so no other
  open cell could be drawn on this credential either. No pool was
  regenerated and no runner was launched.
- **What the ledger now says about the window.** `plan` reads the reset
  statement out of the committed quota error rows and probe rows
  (`provider_window_state` in `results/v22/missing_cells/PLAN.json`, the
  section "What the provider last said" in `docs/V22_MISSING_CELLS.md`): how
  many statements name which window, the last statement, and the interval in
  which it puts the reset. The interval is the stated duration give or take
  the smallest unit the message shows, because whether the provider rounds is
  not observable. It is the provider's statement at a past moment and not a
  measurement: the allowance can be changed on the account, and the tree
  cannot see that. The section is a function of committed files; no clock is
  read when it is written.
- **Guard changes** (`scripts/v22_missing_cells.py`,
  `scripts/v22_missing_cells_cloud.sh`; tests in
  `tests/test_v22_missing_cells.py` and `tests/test_v22_missing_cells_e2e.py`,
  no model call in any test).
  - `window` compares the last committed statement with the clock and exits
    75 while it says the window is closed. It needs no credential and writes
    nothing.
  - `window --probe` asks the provider and journals the answer as a
    `window_probe` row, which is not an invocation and is ignored by
    `journal --check`.
  - The cloud wrapper probes after the environment step and before
    `prepare`. Before this, a resume attempted inside a closed window
    regenerated the pool first and met the refusal only at the run's own
    probe; it now costs one request per model and no pool build. `--no-probe`
    skips the step, as it skips the run's own probe.
  - A probe distinguishes a 429 that names a usage window from an overloaded
    service and from any other 429, and records which. Only the last two are
    repeated, at most twice; a named window is never retried. This narrows
    the gap D104 left ("an overloaded-service 429 is still treated as a closed
    window") at the probe only. Inside a launch the unchanged runner still
    files every 429 as `quota`; the ledger counts the committed quota rows
    that carry no window statement.
  - After each agent launch the guard appends the SHA-256 and size of the
    trajectory file of every successful row to a `traj_digests` sidecar next
    to the shard file, or records that the file was absent, and the batch row
    counts them.
- **A provenance loss this lane found and cannot repair.** Trajectories are
  not committed (D054). The wave-5 lane directories are not on the shared
  machine any more, so the trajectories of the post hoc agent rows drawn in
  that wave (D105) are not available to this lane, and no digest of them is
  committed. Whether a copy exists elsewhere this lane cannot tell. The rows themselves, their run
  sidecars and the journal are unaffected. The digest sidecar applies from
  the next launch on; no launch has been made with it, so the tree holds no
  such file yet.
- **Validation of this lane, stated as it is.** Run at the head: the four
  missing-cells test files and `tests/test_v22_frontier_posthoc.py`; `ruff`
  on the changed files; `plan --check`, `journal --check`, the backtest,
  measured and frontier `--check`; the privacy gate; the provenance gate; the
  frozen gate against the wave-5 head. The full test suite and the full CI
  tier were not run in this lane: the machine is shared and the lane's
  instructions leave broad validation to the integration.
- **Left for the integration.** `PLAN.json`, `docs/V22_MISSING_CELLS.md` and
  the journal changed, so the release indexes, the paper preflight, the
  cross-gzip receipt and the CI receipts must be rebuilt in the order of
  D107. This entry moves the decision-range macro (D073); the macro and the
  tag statement were regenerated here, the PDFs and the arXiv manifest were
  not.
- **Still open.** Everything D105 listed. The same wrapper command resumes
  after the reset; it now stops at the probe until the provider answers. The
  legacy-pool hybrid cell stays blocked.

Reversal clause: revert `scripts/v22_missing_cells.py`,
`scripts/v22_missing_cells_cloud.sh` and the two test files to their D104
state, keeping only the line of `journal_summary` that skips `window_probe`
rows, and rerun `scripts/v22_missing_cells.py plan`; the ledger then reads as
D105 left it. The three `window_probe` rows stay in the journal as a record
that the requests were made. Without that one line the D104 test of the
committed journal fails on them, because it expects every row to belong to a
run.

## D119 (wave-6 lane `adversarial-registered-boundary-review`) — POST HOC: the oracle gate is asked in the other direction; no lookalike outside the injection log, two engine classes matched without a key, and the gate's 100% is asserted on a transcript no arm reads (2026-12-01)

**Status.** Post hoc, exploratory, not registered. No registered number, gate
verdict, frozen file or sealed input changes. Nothing was tagged, uploaded,
deposited, submitted or opened as a pull request.

**The attack.** The registered gate (`PRE-REGISTRATION-V3.md` section 6.1,
`results/v22/design/oracle_gate_*.json`) asks one question: is every injected
defect recomputable from the artifacts. For the eight substantive classes the
frozen oracle answers it at the site `defects.json` names, and the paper's
limitations already say that injected metadata targets which evidence is
recomputed. That sentence had no measurement behind it. Three questions a
reviewer can ask were open:

- A. Does the oracle's own predicate hold at a site that was not injected? If
  it does, the answer key is incomplete by the oracle's own definition and an
  arm that reports the site is charged a false positive.
- B. For the engine classes, how was each injected defect matched, and what
  does the engine emit that matches no injected defect? The gate counts
  neither.
- C. The gate reads the lossless transcript under `truth/`. On the OCR text an
  arm is given, how many injected scan defects does the same predicate
  recompute?

**What was done.** `scripts/posthoc_oracle_converse.py` imports the frozen
oracle and engine and calls them unchanged; it defines no predicate. For A it
passes the frozen check one synthetic record per candidate site, a candidate
being every place the artifacts link the way an injected site is linked
(every ledger entry; every C100 number with a ledger document id carrying it;
every scan by the number in its file name; every scan with each ledger entry
citing its document id). The report states, per row, that every injected site
is inside the examined set. Before turning the gate around the script
reproduces it: its counts equal the sealed gate files, the two known misses
included. Every world directory read was held to its hash in the committed
`POOL_MANIFEST.json`; the worlds themselves are not committed (D055), so a
rebuild needs a regenerated pool.

**What it found.** Figures are generated and are not repeated here:
`results/v22_oracle_converse/SUMMARY.md`, from
`results/v22_oracle_converse/oracle_converse.json`.

- A. On both pools and at every noise level, no site outside the injection
  log satisfies a frozen sited check. The answer key is complete with respect
  to the oracle's own predicates. This is a result in the project's favour and
  is reported as measured. It is bounded: it cannot see a defect the oracle
  has no predicate for (`docs/COVERAGE.md`), and the predicates share their
  vocabulary with the injector, so it also says the generator's benign text
  never uses that vocabulary.
- B. Two engine classes, `layout_violation` and `control_total_forgery`, are
  injected with anchors that carry no key. Under the gate's rule such a defect
  is matched by any finding of the class on the same record type, so for
  these two classes the gate certifies that the engine fired, not that it
  cited the injected line. `unbalanced_entry` is matched by key at a record
  other than the anchor's. The engine also emits `MALHA-SEQ-GAP` findings in
  worlds with no injected `sequence_gap` (the mechanism D068 and D078 named:
  an unrecorded document leaves a numbering hole); the gate does not count
  them and the scorer does.
- C. From the lossless transcript every injected scan defect is recomputed at
  every noise level. From the OCR text under `docs/ocr` the same predicate
  recomputes all of them only under clean scans, where that text is the
  lossless transcript; under scan noise it recomputes a part on the original
  wording and almost none on the reworded slice, and in a few cases the frozen
  value check raises on an amount it cannot parse. The gate's 100% is
  therefore a statement about what the page says, not about what a text arm
  is handed. The paper says the gate reads the oracle cache; it did not give
  the count on the other cache.

**What it does not show.** That the worlds hold no error outside the taxonomy;
that a human auditor would uphold the agents' false positives (D064, D102:
still not judged); anything about a pixel arm, which reads the image. Part C
is not an arm and is not a floor. No arm was rescored.

**What is corrected.** One sentence each in `README.md`, `docs/COVERAGE.md`
(a new section on what the gate does and does not certify) and
`docs/RED-TEAM.md` (attacks 1 and 9, first entry for either). The paper is
not edited here: its limitations sentence stands and is now backed by the
report; carrying the three counts into the paper needs the generated-macro
path and a rebuild of the deposit files, left to the integration.
`make oracle-converse-check` holds the summary to the report and the report
to the hashes of the frozen sources and manifests it read; with
`POOL=<dir>` it recomputes the report from the worlds.

**For a later registration.** Give every anchor a key, or state per class
that the gate is class-level; make the gate count engine findings that match
no injected defect; state on which text the scan-class agreement is asserted
and report it on the arm-visible text as well; run the converse as part of
the gate, since it costs one pass over the pool.

**Reversal.** Delete `scripts/posthoc_oracle_converse.py`,
`tests/test_posthoc_oracle_converse.py`, `results/v22_oracle_converse/`, the
Makefile target, and the three prose additions. No other file depends on
them. If a candidate-site definition is shown to miss a way the artifacts
link a site, part A is withdrawn for the affected class and rerun.

## D120 — wave-6 integration: ten lanes merged, entries renumbered, two unfinished lane runs completed (2026-12-01)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, which since D111 compares
with the previous integrated head). The integration ran no agent episode and
rescored none; no registered point, interval, decision or status changes.
Numbers are not repeated here. Nothing was tagged, uploaded, deposited,
submitted or opened as a pull request. What was validated on the integrated
tree, and what was not, is in `docs/W6_INTEGRATION_REPORT.md` and in the
files under `results/ci/`.

- **What was merged.** As merge commits on `hillclimb/w6-integrated-malha`,
  each from the wave-5 head (`63b22180`), in this order:
  `seed521-adoption-decision`, `hosted-frozen-base-correction`,
  `w4-w5-receipt-archival-semantics`, `hf-fresh-release-order-consolidation`,
  `hf-offline-release-proof`, `writer-atomicity-staged-close`,
  `fp-blind-review-protocol-close`, `preregv3-owner-action-package`,
  `frontier-missing-cells-resumable`,
  `adversarial-registered-boundary-review`. A branch
  `seed521-overlay-implementation` existed on the remote; it was not among
  the results handed to the integration, was not evaluated and is not merged.
- **Renumbering.** All ten lanes appended an entry numbered D110. By the
  D067 rule the entries are numbered in merge order, and a lane whose
  committed protocol carries the number keeps it:
  `results/v3x_seed521/ADOPTION_PROTOCOL.json` names D110 and hashes
  `scripts/v3x_adoption.py`, which states it, so `seed521-adoption-decision`
  is D110 and was merged first. The others are D111 (frozen base), D112
  (receipt archive), D113 (`hf-fresh`), D114 (offline proof), D115 (writer
  atomicity), D116 (false-positive protocol), D117 (owner package), D118
  (missing cells), D119 (oracle converse). The number was changed in each
  lane's own files only, on a preparation commit before its merge; no entry
  already on the wave-5 head was touched. Generated records that state the
  number were rebuilt by their generators where the generator's check asked
  for it (the false-positive protocol manifest and dry-run record, the
  offline proof) and otherwise pass their checks as renumbered.
- **Conflicts.** `docs/DECISIONS.md` (appends, kept in merge order) and
  `Makefile` (target lists and adjacent targets; every target of every lane
  is kept, and `FROZEN_BASE` keeps the empty default of D111). Files that
  several lanes had regenerated (decision-range macro, tag statement, both
  PDFs, arXiv manifest, paper preflight) were taken from no lane and rebuilt
  once on the integrated tree.
- **D110: the artifact the lane could not build.** The lane committed the
  rule, protocol and script and wrote "pending" for two verdicts because its
  build was stopped. The integration ran the lane's unchanged
  `scripts/v3x_adoption.py build` at the lane's commit, twice (once with
  the system Tesseract on the path, once with the pinned one); the two
  artifacts are the same bytes, and that file is committed as
  `results/v3x_seed521/ADOPTION.json`. The note and the D110 entry now state
  what `decide()` returned. `retroactive_readings.X1_anchor` is false, and
  the note, the entry and the report say so. What the integration looked
  at: the unreproduced rows are the two engine-blind arms on one seed of
  the confirmatory design; the world signature is the committed one and the
  counts are the committed ones, and only the loss differs. Whether the
  lane's scoring call differs from the registered runner's on that world
  (for instance in the revenue it passes) or something else is the cause
  was not established. No committed row was changed.
- **D115: the audit the lane could not finish.** `make writers-audit` was
  run to its end on the merged tree, once; `results/v22/WRITERS.json` is its
  report. The bullet of D115 that said the audit had not been rerun, and the
  matching sentence of `docs/REPRODUCTION.md`, now state the run.
- **The D103 closure re-exported, as at wave 5.** D119 changes
  `docs/COVERAGE.md`, which the closure had resolved from the tree, so on
  the merged tree the closure passed only with git and
  `tests/test_prereg_v3_closure.py` failed. `scripts/prereg_v3_closure.py
  export --write` was rerun from a repository that holds the tag (read-only
  there); it embeds that one file more and changes nothing else it derives.
  The owner package of D117 lists the closure among its evidence and was
  rebuilt after it (`make prereg-v3-owner-package`).
- **D119: a date.** The lane dated its entry and its red-team row one day
  after the day of its commit. Both now carry the commit's day.
- **One test changed, not loosened.**
  `tests/test_receipt_archive.py::test_no_archived_record_is_rendered_against_head_or_from_the_slot`
  required every entry of `WAVES` in `results/ci/closing_record.py` to be
  archived, while the script's own text says a later wave adds an entry
  with ref `HEAD`. Wave 6 is that entry. The test keeps every assertion for
  archived waves, adds that the archived set equals `ARCHIVE` of
  `receipt_index.py`, and requires the open wave to be rendered from the
  top-level slot against `HEAD` with no archive directory. One constant in
  `tests/test_frozen_base.py` was renamed to follow D111.
- **Closing record.** `results/ci/closing_record.py --wave w6` renders
  `results/ci/W6_CLOSING.md` from the top-level receipts; the wave-4 and
  wave-5 records are unchanged and still check against their own commits.
- **Wave-5 verifier findings.** The report lists no blocking finding. Its
  non-blocking findings: `make hf-fresh` stale at a closed head (D113), the
  `STAGED` declaration (D115, and the audit above), the hosted frozen base
  (D111), the wave-4 record's verdict read at a later head (D112). The
  open-by-design items stay open (next bullet).
- **Not done.** The `prereg-v3` tag is not pushed (D117 is a package for
  the owner, who has not decided). Nothing is on Hugging Face (D114 shows
  what can be shown without a credential). No human false-positive verdict
  exists (D116 is the machine side). No open frontier cell was advanced
  (D118). The seed-521 design is not adopted (D110). The outcome of the
  closing run is in `results/ci/W6_CLOSING.md` and
  `results/ci/RELEASE_CLOSURE.md`, not here.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. To withdraw the integration's own additions, revert
the commits that add `results/v3x_seed521/ADOPTION.json` (the note and D110
then read "pending" again), `results/v22/WRITERS.json` of this wave (D115
then reads as the lane wrote it and `make writers-check` fails), and the
wave-6 entry of `results/ci/closing_record.py` with its test change.

## D121 (wave-6 lane `seed521-overlay-implementation`, merged in wave 7) — POST HOC: the scripted floors on overlay worlds under the frozen and the patched engine; the generation gate drafted for `src/` as a second patch; the suite run against the patched copy; J150 citations counted in committed rows; nothing is adopted (2026-12-01)

Post-freeze entry, exploratory, continuing D099. No frozen file is edited:
nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No file D099 hashed is edited
(`make seed521-overlay-check` still rebuilds its report). No gate file is
rewritten, no agent or API was called, no episode was rescored and no
reported number changes. Every reading below is a field of
`results/v3x_seed521/migration/REPORT.json` (written by
`scripts/v3x_migration_check.py build`) or of
`migration/gen3_draft/PINNED_TESTS.json` (`... pinned`); the artifact is
cited instead of the value. The note is `docs/V3X_SEED521_OVERLAY.md` §8. If
the integration renumbers this entry, the lane number is the one in the
worker branch.

D099 listed what it had not done. This entry authorises additions outside
the frozen paths that do four of those things.

- **Floors on overlay worlds, under two engines.** `file_as_is`,
  `flag_everything` and `malha_rules` (neutral profile) are run on each
  overlay world twice: by the frozen `src/`, and by a scratch copy of `src/`
  with the two draft patches, in a child interpreter. Three pools on seeds
  8101–8160: the class draw, overt and subtle, as D099 built them, and one
  new pool with the J100 break alone, added because the class draw puts few
  breaks on synthetic rows (D099) and the predicted change would otherwise
  rest on a handful of worlds. The readings are
  `held_out_range_8101_8160.<pool>.floors`, `.j100`, and `all_pools`; the
  same on 8001–8060 is `development_range_8001_8060`. The pools share seeds,
  so `all_pools.worlds` counts worlds, not independent companies. What D084
  predicted for `malha_rules` is `all_pools.j100.on_a_synthetic_row` against
  `.on_an_analytic_row`; it is a statement about a scripted arm that flags
  every engine finding, on worlds no agent has seen.
- **The gate drafted for `src/`.** `migration/gen3_draft/gate.patch` applies
  after `src.patch` and adds `forge/gate.py` (`precheck`, `gate_dir`,
  `generate_gated`), calls it from `malha generate` and from
  `eval.runner.generate_pool`. It is D099's migration item 2 written out. It
  is **not applied**. Worlds written through it in the copy are compared
  with the overlay's (`M1`), and three counterfactuals are run in the copy
  (`gate_patch.counterfactuals`): the aggregate rule unmapped, mapped, and
  no rule named for J150.
- **A protocol before the floors.** `results/v3x_seed521/migration/PROTOCOL.json`
  (six pass rules, the readings without a rule, hashes of the code) was
  committed before any floor was run on the range; `build` refuses
  otherwise. It states what was already known: D099 had built and gated the
  class-draw worlds of the range, so the range is held out for the floor
  readings and for the J100-alone pool, not for generation. The verdict per
  rule is `protocol.verdict`; files changed since are
  `protocol.hashed_files_changed_since_the_protocol`. A pass confers
  nothing (`protocol.confers`). The work tree of this lane was deleted from
  outside twice while a build was running, once before the protocol file in
  the branch was written and once after; no output of either build was read,
  and the protocol in the branch is the file the report hashes.
- **The patched engine on worlds of the frozen generator.**
  `development_range_8001_8060.frozen_generator_worlds_read_by_the_patched_engine`
  and `d054_d069_seeds_design_check`: `malha_rules` with the patched engine
  recovers the synthetic-row J100 break and is charged for `INV-J150-I355`,
  which fires on the J150 top row of every 2.2 world (D099) and maps to no
  class. Both effects are in the fields; on a 2.2 pool the second is in every
  world and the first only where a break is on a synthetic row. This is why
  D099's migration item 4 says old pools are read with their own source. The
  three D054/D069 worlds are rebuilt in memory as a design check (D056); no
  committed floor shard is read or changed.
- **The suite against the patched copy.** `PINNED_TESTS.json` lists the
  tests that pass on the frozen source and fail on the copy
  (`tests_that_fail_only_on_the_patched_copy`, `by_file`). It is what an
  adopting entry has to re-pin or retire, not a defect list; no test was
  changed to pass. It is one run on one machine and has no `--check` in
  `make validate`.
  `frozen_source_failures` lists what failed on the frozen side of that
  run: the harness puts pytest's temporary directory under the work tree, so
  a test that needs a directory outside any git tree
  (`tests/test_prereg_v3_remote_anchor.py`) fails there on both sides and
  passes in `make test`. The script is hashed by the protocol and was not
  changed to move the directory.
- **J150 in committed episodes.** D099 left open whether an agent cited the
  J150 top row. `episodes_j150` counts, over every tracked `results/**/*.jsonl`
  whose rows carry `findings`, the citations whose record is J150 and the
  other findings whose text names it, by file. It is a count; no finding is
  judged and no row rescored.

Not done, and not claimed:

- The fix. `src/` is as it was; `make validate` gates the frozen oracle.
  Seed 521 and D056's condition are where D099 left them.
- Any agent on an overlay world. The floors are scripted arms.
- `mild_scan`, `noisy_scan`, non-12-month worlds, I052 aggregation codes,
  and the state coupling between injectors: as in D099.
- Whether a finding that cites J150 in a committed row was right, and what
  it was priced.
- `scripts/generate_v22_pool.py`'s successor. `gate.patch` covers
  `malha generate` and `generate_pool`; the registered-pool script is
  outside `src/` and is not drafted.
- No new seed range was drawn. 8001–8060 and 8101–8160 remain spent.
- The release indexes, the cross-gzip receipt, the release closure record
  and the CI receipts (D107 order) are not regenerated in this lane. The
  decision-range macro and tag statement (D073), the PDFs, the arXiv
  manifest (D075) and the paper preflight (D085) were regenerated on the
  worker branch and are **not** taken by the wave-7 merge (merge note
  below); the integrated head rebuilds them once.

Reversal clause: delete `scripts/v3x_migration_check.py`,
`tests/test_v3x_migration_check.py`, `migration/gen3_draft/gate.patch`,
`migration/gen3_draft/PINNED_TESTS.json`, `results/v3x_seed521/migration/`,
§8 of the note and the three make targets; no registered artifact, gate or
D099 file depends on them. If a later entry applies either patch under
`src/`, it supersedes the drafts and must rerun the pinned list at its own
head. If a reading here is found to state more than its artifact shows, the
entry is corrected by a new dated entry, not edited.

**Merge note (wave 7, lane `seed521-adoption-postanchor`).** This entry was
written on the worker branch `hillclimb/w6/malha-seed521-overlay-implementation`
(head `45af5aff`), which the wave-6 integration did not merge (D120). It is
merged here from that head. What the merge changed, and nothing else:

- **The number.** The branch numbered the entry D110, which the wave-6
  integration gave to lane `seed521-adoption-decision`. The entry is D121
  here, and the integration may renumber it again; the lane name in the
  heading is the reference. The files the lane's protocol hashes
  (`scripts/v3x_migration_check.py`, `migration/gen3_draft/gate.patch`) and
  the three generated files (`results/v3x_seed521/migration/PROTOCOL.json`,
  `REPORT.json`, `migration/gen3_draft/PINNED_TESTS.json`) still say "D110":
  they are byte-for-byte the branch's, because editing a hashed file would
  make `protocol.hashed_files_changed_since_the_protocol` non-empty and the
  report could then only be restored by a rebuild. In those five files
  "D110" means this entry, not the adoption entry. The Makefile, the note
  and `docs/REPRODUCTION.md` carry the new number.
  `tests/test_v3x_seed521_postanchor.py` pins the five files to the
  branch's blobs and the alias to this paragraph.
- **One bullet above** (the last of "Not done"). On the branch it said the
  decision range, PDFs, arXiv manifest and paper preflight had been
  regenerated. Those six files are taken from the wave-6 integrated head in
  this merge, not from the branch, so the bullet now says that.
- **What was checked at the merged tree, without a rebuild.** Every file
  hashed by `results/v3x_seed521/migration/PROTOCOL.json` has the hash the
  protocol records, and the J150 citation count over the tracked episode
  files is the one in the report
  (`tests/test_v3x_seed521_postanchor.py`). `make seed521-migration-check`
  (the full rebuild) was **not** run in this lane.
- **What is stale and stays stale.** `migration/gen3_draft/PINNED_TESTS.json`
  is one run of the suite as it stood on the worker branch, before the ten
  wave-6 lanes added tests. It lists what failed on the patched copy then;
  tests added since are not in it on either side. It was not rerun here
  (two full suite runs). An adopting entry reruns it at its own head, as the
  reversal clause above already requires.
- **The revenue input.** The floors of `REPORT.json` are priced with
  `truth/company.json` `receita_bruta_periodo`, as `malha eval` does and as
  `scripts/v3x_adoption.py` did; the registered runner reads `world.json`
  `truth_fields.receita_bruta` (D122). The overlay ranges have no committed
  row to reproduce, and every rule of the migration protocol compares the
  two engines on the same world with the same revenue, so the input does
  not enter a verdict; the loss totals in the report are in the lane's
  input, not the registered runner's. How often the two fields differ on
  overlay worlds was not measured.

## D122 (wave-7 lane `seed521-adoption-postanchor`) — POST HOC: the seed-521 adoption rule read again with the registered runner's revenue input; the anchor holds, the earlier artifact's failure is that input and nothing else, no verdict moves; the unmerged overlay branch is merged as D121; nothing is adopted (2026-12-02)

Post-freeze entry, exploratory, not confirmatory, continuing D110 and D121.
No frozen file is edited: nothing under `src/`, no `PRE-REGISTRATION*.md`,
`CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no sealed result input.
`scripts/v3x_adoption.py`, `results/v3x_seed521/ADOPTION_PROTOCOL.json` and
`results/v3x_seed521/ADOPTION.json` are byte-for-byte what D110 left; no text
of D110 is edited. No agent or API was called, no committed row was rescored
and no reported number changes. Every reading below is a field of
`results/v3x_seed521/ADOPTION_POSTANCHOR.json`, written by
`scripts/v3x_adoption_postanchor.py build` (`make seed521-postanchor`,
compared by `make seed521-postanchor-check`); the artifact is cited instead
of the value. The note is `docs/V3X_SEED521_ADOPTION.md` §8 and §9. If the
integration renumbers this entry, the lane name in the heading is the
reference; the script, the protocol and the artifact say "D122" and are
hashed, so they keep it.

**Why.** D110's artifact has `retroactive_readings.X1_anchor` false, and the
rule then leaves `retroactive_use.on_evidence` uninterpreted. The wave-6
verifier traced the unreproduced rows to one input: the child of
`scripts/v3x_adoption.py` prices a world with `truth/company.json`
`receita_bruta_periodo`, and the registered runner
(`scripts/run_v2_ablation.py::_world_ctx`) prices it with `world.json`
`truth_fields.receita_bruta`. The verifier showed this on one seed. This
entry measures it over both registered designs and asks the lane's question
again: adopt, reject or defer.

**How, without editing a hashed file.** The new script imports
`scripts/v3x_adoption.py`, replaces the revenue line of its child source
(each replacement is asserted to apply exactly once), and passes the
readings to the same `decide()`. The child also prices every arm with the
lane's input, so one build gives both views. The four checks below, and what
is concluded if each fails, were committed in
`results/v3x_seed521/ADOPTION_POSTANCHOR_PROTOCOL.json` before the build;
`build` refuses otherwise. The protocol states what was known then
(`what_was_known_when_this_was_written`): the verifier's report had been
read, so `A1` and `A4` were expected, and the code had been run on a few
seeds of each design that do not include the seed the verifier names.

**The checks** (`checks`):

- `A1`: holds. With the registered input, the frozen generator's worlds read
  by the frozen engine reproduce every committed clean row of every scripted
  arm in both designs
  (`registered_pool_designs.*.frozen_generator_worlds.committed_rows_reproduced_by_the_frozen_engine`).
- `A2`: holds. The same build priced with the lane's input equals the
  committed `ADOPTION.json` in every block the rule reads
  (`against_the_committed_artifact.lane_input_view_of_this_build.paths_that_differ_from_the_committed_artifact`
  is empty). So the input is the only difference between D110's artifact and
  this one, and D110's build was otherwise reproduced a second time.
- `A3`: holds. The five design readings (`evidence`) have the values D110's
  artifact has.
- `A4`: holds. An arm's loss differs between the two inputs only in worlds
  whose two revenue fields differ (`revenue_input.by_design`, which lists the
  seeds, both revenues, and each loss that depends on the input).

**The verdicts** (`decision_by_rule`, the unchanged rule):

- `retroactive_use`: reject. It was rejected on principle (D056) in D110 and
  still is. What changes is `on_evidence`: with the anchor holding, the rule
  reads `X2_committed_floor_rows_would_change` and
  `X3_agent_rows_fed_by_the_frozen_engine`, both non-zero, and returns reject
  on evidence as well. This is the stronger form of the rejection D110 could
  not state: reading a committed pool with the draft engine would change
  committed floor rows, and committed agent rows were fed by the frozen
  engine's output.
- `src_adoption_now`: defer. No design reading is false; the four
  preconditions (`preconditions`) are unmet as before. None of them can be
  met by a lane: two need the owner.
- `design_of_record`: retain.

No verdict differs from D110's
(`against_the_committed_artifact.registered_input_against_committed.verdicts_changed`).
The loss totals of `file_as_is` and `flag_everything` on the confirmatory
design differ from D110's artifact in the fields listed in
`...registered_input_against_committed.paths_that_differ`. The same list
holds the anchor's reproduced-row counts for those two arms and the two
fields the anchor decides. No other field differs: no gate reading, no
J100 reading and no reading of an arm that uses the engine.

**What this adds to the root cause.** The two revenue fields differ in a
minority of worlds of each design, and in a different set of seeds under the
draft generator than under the frozen one
(`revenue_input.by_design.*.{frozen,draft}_generator_worlds.seeds_whose_two_revenue_fields_differ`).
In the artifact a loss depends on the input only for `file_as_is` and
`flag_everything`; the verifier attributes that to a defect those arms are
charged for whose loss is computed from revenue, which this build does not
test. In the frozen-generator worlds it is one seed of the confirmatory
design, the seed the verifier found, and none of the subtle design. Why the two fields differ inside the frozen generator is not
established here. `src/malha/cli.py` reads the same field as D110's script,
so `malha eval` prices such a world differently from the registered runner;
that is frozen source and is not edited.

**The overlay branch.** The lane's other question was the unmerged wave-6
branch `hillclimb/w6/malha-seed521-overlay-implementation`. It is merged at
its pushed head as D121, renumbered, with its hashed files unchanged and the
regenerated paper files not taken; D121's merge note says what was and was
not checked. It is merged because it is additive, outside every frozen path,
and its protocol hashes still hold in this tree
(`migration_files_in_this_tree`). Merging it adopts nothing: the rule does
not count those files (`migration_files_in_this_tree.counted_by_the_rule`),
and `make seed521-migration-check` was not rerun here.

Not done, and not claimed:

- The fix. `src/` is as it was. Seed 521 and D056's condition are where D099
  left them. Nothing is conferred on seeds 601–660 or 701–730.
- D110's text and artifact are not corrected or replaced. `ADOPTION.json`
  still says the anchor does not hold, which is true of the input it used;
  this entry and its artifact are the reading with the registered input.
  Which of the two a later document cites is for the integration, and the
  D110 sentence the verifier quoted as contradicting its artifact is left to
  the entry that corrects it.
- `mild_scan`, `noisy_scan`, external-transcript arms, any agent on a draft
  world: as in D110.
- The revenue fields on overlay worlds (seeds 8001–8060, 8101–8160) were not
  compared. D121's floors are in the lane's input; its rules compare two
  engines on the same world, so the input does not enter a verdict there.
- `PINNED_TESTS.json` was not rerun at this tree (two full suite runs).
- The decision-range macro, the PDFs, the arXiv manifest, the paper
  preflight, the release indexes and the receipts are not regenerated in
  this lane; the integrated head rebuilds them once.
- The full suite and `make validate` were not run in this lane (shared
  machine); `tests/test_v3x_seed521_postanchor.py` and
  `tests/test_v3x_seed521_adoption.py` were.

Reversal clause: delete `scripts/v3x_adoption_postanchor.py`,
`tests/test_v3x_seed521_postanchor.py`,
`results/v3x_seed521/ADOPTION_POSTANCHOR_PROTOCOL.json`,
`results/v3x_seed521/ADOPTION_POSTANCHOR.json`, §8 and §9 of the note and the
two make targets; D110's artifact and rule do not depend on them. The merge
of D121 is reversed by D121's own clause. If a later entry corrects
`scripts/v3x_adoption.py` itself and rebuilds `ADOPTION.json`, that entry
supersedes this artifact and must say the adoption protocol's hashed file
changed. If a reading here is found to state more than its artifact shows,
the entry is corrected by a new dated entry, not edited.

## D123 (wave-7 lane `d110-anchor-contradiction-correction`) — POST HOC: D110 contradicts its own artifact in one sentence, which is withdrawn here; the false anchor is an input mismatch in the adoption script, not a pool that fails to reproduce; the hashed script is not corrected and the artifact is not rebuilt (2026-12-02)

Post-freeze entry, exploratory, correcting D110 (the wave-6 entry whose lane
is named in `corrects_entry_of_lane` of the artifact below). It answers
blocking finding 3 of the wave-6 independent verifier report and its
non-blocking finding 1. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. The text of D110 is not edited; neither is
`scripts/v3x_adoption.py`, `results/v3x_seed521/ADOPTION_PROTOCOL.json` or
`results/v3x_seed521/ADOPTION.json`. No committed row is rewritten, no agent
was run and no reported number changes. Every reading is a field of
`results/v3x_seed521/ANCHOR_CAUSE.json`, written by
`scripts/v3x_adoption_anchor.py build`; the artifact is cited instead of the
value. If the integration renumbers this entry, the lane name in the heading
is what the test and the artifact refer to.

This entry authorises one addition outside the frozen paths: a second script
that imports the adoption script unchanged, its artifact, its test, two
Makefile targets and one appended section of `docs/V3X_SEED521_ADOPTION.md`.

- **What D110 got wrong.** One bullet of D110 says the anchor does not hold
  and that `retroactive_use.on_evidence` is therefore not interpreted. A
  later bullet of the same entry says: "The frozen side of the comparison
  reproduces the committed clean rows (`X1_anchor`); without that the
  evidence ground would not be read." `results/v3x_seed521/ADOPTION.json`
  has `retroactive_readings.X1_anchor` false and
  `decision_by_rule.retroactive_use.on_evidence` "not interpreted". The
  quoted sentence is false of the artifact D110 cites and is **withdrawn**.
  The sentences before it in that bullet present the evidence ground as
  read; on the artifact of record it is not read, and they are to be taken
  as descriptions of fields, not as a ground of the verdict. The same holds
  for the words "and, separately, on what §3 measures" in §1 of the note.
  D110's first statement stands: on the artifact of record the rejection of
  retroactive use rests on D056 alone. D110's text stays as written, so the
  record shows what was said; this entry is its correction.
- **The cause, which D110 and D120 left open.** `scripts/v3x_adoption.py`
  prices each rebuilt world with `truth/company.json`
  `receita_bruta_periodo`. The registered runner
  (`scripts/run_v2_ablation.py`, `_world_ctx`) prices with `world.json`
  `truth_fields.receita_bruta`, and each committed row carries the revenue
  it was priced with (`revenue_fields`, `readers_on_this_tree`). The second
  script rebuilds the frozen-generator worlds of both registered designs,
  reads both fields, runs the six scripted arms once and scores the same
  findings under each field with the frozen scorer:
  - every committed clean row's world signature, defect list and revenue are
    rebuilt, the revenue under the registered field
    (`registered_pool_designs.*.committed_rows_whose_*`);
  - priced as the adoption script priced it, the anchor count is the one in
    the adoption artifact (`anchor.as_built`,
    `anchor_as_built_equals_the_adoption_artifact`);
  - priced with the registered field, every committed clean row is
    reproduced (`anchor.registered`, `rows_not_reproduced.registered`);
  - the rows lost as built have the same world and the same tp, fp and fn
    and differ in the loss alone, and they are exactly the world-arm rows
    whose score the choice of field moves (`rows_not_reproduced.as_built`,
    `world_arm_rows_whose_score_differs_between_the_fields`).
  `cause_established_as_the_revenue_field` is true only when all four hold on
  the whole designs. So the registered rows reproduce. The frozen generator
  and the frozen engine are deterministic here; the adoption build compared
  them with the committed pool through a different input.
- **Why the two fields differ.** The two fields differ in some worlds of
  each design (`worlds_where_the_two_fields_differ`,
  `seeds_where_the_two_fields_differ`), and the difference reaches a score
  only where a loss depends on revenue. As the frozen source reads
  (`src/malha/forge/generator.py`), `receita_bruta_periodo` is derived from
  the ledger again after injection and `truth_fields.receita_bruta` is the
  simulated sales total. That is a reading of the source, not a measurement
  of this lane.
- **Decision: `scripts/v3x_adoption.py` is not corrected and
  `results/v3x_seed521/ADOPTION.json` is not rebuilt.** The artifact of
  record keeps `X1_anchor` false and the evidence ground uninterpreted. The
  reasons:
  1. The script is hashed by
     `results/v3x_seed521/ADOPTION_PROTOCOL.json`. The protocol's claim is
     that the rule and the code were fixed before the build. Changing the
     line that reads the revenue changes the hash; the artifact's own
     `protocol.hashed_files_changed_since_the_protocol` would then name the
     script, and
     `tests/test_v3x_seed521_adoption.py::test_no_file_hashed_by_the_protocol_has_changed_since`
     would fail, as it should.
  2. A rebuilt artifact would be a second build, made after the first
     outcome was read, by code changed because of that outcome. It could not
     be presented under the first protocol. It would need a new protocol
     file, committed before the rebuild and saying what was known, and a
     dated entry naming the hashed file that changed.
  3. The revenue enters every loss of the adoption build, not only the
     anchor. A corrected script reprices the three other cells (frozen
     worlds under the draft engine, draft worlds under either engine), so
     loss readings of `ADOPTION.json` could move. That is not measured here
     (`not_measured_here`).
  4. Nothing is gained by it. With the anchor read on the registered field
     and every other reading taken from the adoption artifact, the unchanged
     `decide()` returns the same three verdicts; one field differs
     (`rule_on_the_registered_field_reading.verdicts_that_differ_from_the_artifact_of_record`,
     `.fields_that_differ_from_the_artifact_of_record`).
- **The verdicts are unchanged**, as `decision_by_rule` of the artifact of
  record gives them: `retroactive_use`: reject; `src_adoption_now`: defer;
  `design_of_record`: retain. Nothing is adopted.
- **What the reading on the registered field is, and is not.** It is post
  hoc: made after `X1_anchor` was seen false, with a script written to
  explain that. It does not replace the recorded reading and it does not
  restore the withdrawn sentence. What it supports is narrower: D110's
  caution that "the frozen side of the comparison is not shown to be the
  committed pool row for row" is answered for the frozen-on-frozen cell (it
  is the committed pool, under the registered field), and stays open for the
  loss amounts of the other three cells, which were priced with the other
  field and are not repriced.
- **A second reader of the same field, in frozen source.**
  `src/malha/cli.py` (`eval`) reads `receita_bruta_periodo`, as the adoption
  script does (`readers_on_this_tree`). So `malha eval` and the registered
  runner price a world differently wherever the fields differ and a loss
  depends on revenue; among the committed clean rows of the two designs that
  is the rows listed in
  `world_arm_rows_whose_score_differs_between_the_fields`. `CONTRACTS.md`
  names `receita_bruta_periodo` in its fine table; the committed rows were
  priced with the other field. Which field is the contract's quantity on a
  world where they differ is the owner's question and is not decided here.
  No frozen file is edited for it, no committed row is repriced, and no
  reported number is restated. It predates wave 6.
- **Seeds.** Only the two registered designs are rebuilt, in scratch, and
  deleted; the script asserts that no seed outside a spent range is built.
  This is a design check on spent seeds and confers nothing on 601–660 or
  701–730 (D056).

Not done, and not claimed:

- A corrected adoption build. Whoever wants one writes the protocol first
  (reason 2).
- Repricing of the three other cells of the adoption build; `mild_scan`,
  `noisy_scan`; any world outside the two designs; any agent.
- A statement about which revenue field is right, or any change to the
  scorer, the CLI, the runner or a committed row.

Tests: `tests/test_v3x_adoption_anchor.py` (one world is built, seed 658;
the designs are read from the artifact). `make seed521-anchor-cause-check`
rebuilds the artifact and fails on drift (minutes on an idle machine).

Reversal clause: if a clone does not rebuild the artifact (`build --check`),
or rebuilds `cause_established_as_the_revenue_field` false, the cause is
withdrawn for that clone's platform and D110's "not established" stands
again; the withdrawal of the quoted sentence does not depend on the build
and stands either way. If the owner authorises a corrected adoption build by
a dated entry with a new protocol, the artifact of record is what that build
writes and this entry's reading on the registered field is superseded by it.
Removing `scripts/v3x_adoption_anchor.py`, its test, its artifact, the two
Makefile targets and §10 of the note restores the previous state; no
registered artifact depends on them.

## D124 (wave-7 lane `anchor-revenue-field-rootcause`) — POST HOC: a world carries its gross revenue twice; the registered rows were priced on the `world.json` field, `malha eval` and the adoption script price on the `truth/company.json` field; the two unreproduced anchor rows are that difference; no registered number changes (2026-12-02)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. The number is the lane's; the integration may renumber it
(`DECISION` in `scripts/posthoc_revenue_field.py` is the one place the
generated files take it from).

**What was open.** The wave-6 integration committed
`results/v3x_seed521/ADOPTION.json` with `retroactive_readings.X1_anchor`
false and wrote that the cause was not established (D110 as amended, D120).
The wave-6 verifier traced it to the revenue passed to the scorer and asked
for a dated entry. It also noted that `malha eval` reads the same field as
the adoption script, so the frozen command and the registered runner price
one world differently. Neither had a committed measurement.

**The two fields.** Both are written by the frozen generator
(`src/malha/forge/generator.py`), which is not changed here.

- `world.json` `truth_fields.receita_bruta`: the sum of the simulated
  monthly sales (`forge/economy.py`). It is set before defects are injected,
  and the world signature hashes it.
- `truth/company.json` `receita_bruta_periodo`: the net credit on the
  revenue accounts of the ledger (`forge/ledger.py`), recomputed after
  defects are injected.

An injected defect that removes or changes a ledger entry on a revenue
account moves the second and not the first. `CONTRACTS.md` names the fine
base `receita_bruta_periodo`, in the world schema and in the fine table; it
does not name `truth_fields`.

**What was done.** `scripts/posthoc_revenue_field.py` defines no generator,
loss or scorer. It imports the frozen ones and calls them unchanged, builds
worlds in memory or in scratch, and rewrites no committed row. It hashes the
frozen sources it calls and every committed file it reads, and its check
fails when one moves. Six parts:

- A. Every world of the two registered pool designs is built with its
  registered class list and again with no injection; both fields are
  recorded, and for a world where they differ, the ledger entries that moved
  the revenue accounts and the injected defect each belongs to.
- B. Every injected defect is priced by the frozen `defect_exposure` on each
  field.
- C. Every committed row of the two pools is rescored by the frozen scorer
  from the findings and defects the row stores, on each field, and compared
  with the stored loss.
- D. The world part B singles out is emitted, held to its hash in the
  committed pool manifest, and priced by the real `malha eval` command and
  by the registered runner's own `_world_ctx`
  (`scripts/run_v2_ablation.py`); both are compared with the committed clean
  rows.
- E. The clean rows that move in C are compared, per arm and design, with
  the rows `ADOPTION.json` reports as not reproduced, and that file's
  frozen-side totals with the committed rows summed on each field.
- F. Every tracked file under `src/` and `scripts/` that reads either field,
  by the field it reads.

**What it found.** Figures are generated and are not repeated here:
`results/v22_revenue_field/SUMMARY.md`, from
`results/v22_revenue_field/revenue_field.json`.

- Cause of the difference. Built without injection, the two fields are equal
  in every registered world, and injection never changes the `world.json`
  field. Where the fields differ, the difference equals the revenue moved by
  the ledger entries an injected defect touched, to the cent, and every such
  entry is attributed to one injected class: a sale whose posting was
  dropped, a sale posted at another value, or, in one world, the line an
  unbalanced entry scaled. The fields differ in a minority of the worlds of
  each design; the count and the seeds are in part A and agree with the
  verifier's.
- Where it reaches a loss. The revenue enters the loss through the
  presentation fine and through the cap of the operation fine. In the
  registered pools the cap never binds differently on the two fields, and
  exactly one injected defect has a different exposure: the unbalanced entry
  of confirmatory seed 658, which is priced as presentation and is itself
  the defect that moved the revenue. No world of the subtle design is
  reached.
- The committed rows. Every committed row of both pools stores the
  `world.json` field and its stored loss is reproduced on that field from
  the findings it stores. Repriced on the `truth/company.json` field, the
  rows that move are those of seed 658 in the arms that miss the unbalanced
  entry, at each noise level; each moves by the exposure difference of part
  B. No other row and no row of the subtle design moves.
- The two entry points. On the regenerated seed-658 world, whose hash is the
  committed one, the registered runner returns the committed loss for each
  of the three scripted arms. `malha eval` returns a different loss for the
  two arms that miss the defect and the same loss for the engine arm, which
  finds it. The counts are the same through both.
- The anchor. The clean rows `ADOPTION.json` reports as not reproduced are,
  arm by arm and design by design, the clean rows that move on the
  `truth/company.json` field, and that file's frozen-side totals equal the
  committed rows summed on that field for every arm. `X1_anchor: false` is
  therefore an input difference in `scripts/v3x_adoption.py`, not
  non-determinism and not a row that fails to reproduce. This agrees with
  the verifier's reading and adds the committed measurement.
- Who reads which. The registered runner and the scripts that post-process
  its rows read the `world.json` field. `src/malha/cli.py` (`malha eval` and
  `malha rollout`), `scripts/v3x_adoption.py` and two kernel scripts read
  the `truth/company.json` field. Part F lists files and lines.

**The resolution.**

1. *The field of record for every registered v2.2 number is `world.json`
   `truth_fields.receita_bruta`.* This is a statement of what the committed
   rows were priced on, shown in part C, not a choice made now. No row is
   repriced and no table changes.
2. *The registered runner does not read the field `CONTRACTS.md` names.*
   This is a deviation of the runner from the letter of the frozen contract.
   It is declared here with its measured reach on the registered pools (part
   C: the rows, the cells whose sums move, and by how much) and is not
   fixed: the contract, `src/` and the registered rows are frozen. This
   entry does not say which of the two the statute means. A property, not a
   ruling: the `world.json` field does not depend on what was injected, so
   on it the price of a missed presentation defect is the same whatever else
   the world holds; on the other field the price of a miss depends on the
   injection, including on the missed defect itself.
3. *A script that claims to reproduce a committed row must take its revenue
   the way the row did*, from `_world_ctx` of `scripts/run_v2_ablation.py`
   or from the row's own `receita_bruta`. `scripts/v3x_adoption.py` did not.
   That script is hashed by its protocol and is not edited here; a reading
   of the adoption rule with the runner's input is a separate lane's dated
   entry (wave-7 lane `seed521-adoption-postanchor`), and D110's sentence
   that the frozen side reproduces the committed rows is corrected by the
   lane that owns D110. This entry supplies the cause both need.
4. *`malha eval` on one world is not a reproduction of a registered row.*
   `src/malha/cli.py` is frozen and keeps its field. `docs/REPRODUCTION.md`
   now says so next to the command, and
   `scripts/posthoc_revenue_field.py price <world>` prints one world priced
   through both entry points.

**What it does not show.** Which field the statute means. Anything about the
legacy pool rows (seeds 501-530): their generator version is not the
tree's, so their second field cannot be rebuilt here. Anything about the
two kernel scripts that read the `truth/company.json` field: what they
produced was not re-examined. Other loss profiles than `neutral`. In part C
the findings are the stored ones and no arm is rerun; only part D reruns
arms, the three scripted ones, on one world under clean scans. Whether a
future pool would be reached more often: the reach depends on which
presentation-priced defect shares a world with a revenue-moving one, and
that is a property of a class list, not of the generator.

**What is added.** `scripts/posthoc_revenue_field.py`,
`results/v22_revenue_field/` (report and generated summary),
`tests/test_posthoc_revenue_field.py`, `make revenue-field` and
`make revenue-field-check`, one paragraph in `README.md`, a section in
`docs/COVERAGE.md`, a row in `docs/RED-TEAM.md` and a note in
`docs/REPRODUCTION.md`. The tests type no figure: each expectation is a
relation between generated values (every row stores the `world.json` field;
the rows that move are the rows that miss a defect part B names, by that
defect's difference; the unreproduced anchor rows are the rows that move),
and two tests rebuild the one world and price it through both entry points
again. The decision-range macro of the paper is not regenerated in this
lane (the committed PDFs and the arXiv manifest depend on it); as in waves
5 and 6 that is left to the integrated head, and until then
`make provenance-gate` and the decision-range test report the new entry.

**For a later registration.** Carry one revenue field, or name both and say
which prices what. Have the contract, the runner and the CLI read the same
one, and gate it: a test that prices one injected world through every entry
point. Say whether the fine base is the revenue of the books as filed or of
the economy before injection. Record the field's name, not only its value,
in each row.

**Reversal.** Delete `scripts/posthoc_revenue_field.py`,
`tests/test_posthoc_revenue_field.py`, `results/v22_revenue_field/`, the two
Makefile targets and the four prose additions. No other file depends on
them, and no registered number moves either way. If a reader of either
field is shown to be missing from part F, or a revenue-moving injection to
be missing from part A, the affected part is withdrawn and rerun.

## D125 (wave-7 lane `adversarial-paper-provenance-review`) — POST HOC: the registered v2.2 rows are priced on the revenue fixed before injection, not on the `receita_bruta_periodo` the contract and the paper name; the two figures are measured against each other; one sentence of D110 is corrected against its own artifact (2026-12-01)

Post-freeze entry, exploratory. No frozen file is edited: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. No committed row, gate file or registered
point, interval, decision or status changes, and no agent was run. Every
figure is a field of `results/v22/posthoc_revenue_base/revenue_base.json`,
written by `scripts/posthoc_revenue_base.py`; the artifact is cited instead
of the value. If the integration renumbers this entry, the lane name in the
heading is what the script, the test and the artifact refer to.

This entry authorises one addition outside the frozen paths: that script,
its three outputs, its test, two Makefile targets, and the wording below in
the paper, the README and `docs/RED-TEAM.md`.

- **What was wrong in the paper.** The loss-model paragraph of
  `paper/malha.tex` said the revenue of the fine table is
  `receita_bruta_periodo`, the name `CONTRACTS.md` uses. The runner that
  produced every v2, v2.1 and v2.2 row reads another field (`sources` in the
  artifact gives file and line for each statement, checked as substrings of
  the files as they are):
  - `world.json` `truth_fields.receita_bruta` is the sales the generator
    simulated, fixed before defect injection. The registered runner prices on
    it.
  - `truth/company.json` `receita_bruta_periodo` is re-derived from the ledger
    after injection. `malha eval` and `malha rollout` in the frozen CLI price
    on it, and so does `scripts/v3x_adoption.py`.
- **What was measured.** The registered worlds of the two regenerated pools
  are rebuilt in memory by the frozen generator and must equal the committed
  rows on signature, generator version, defect list and revenue
  (`worlds.*.worlds_equal_to_the_committed_rows`). Every committed row of
  those pools is reproduced to the cent on the first figure
  (`committed_neutral_loss_reproduced_on_the_registered_figure`) and repriced
  on the second with the registered matching.
  - Worlds where the figures differ:
    `worlds.*.worlds_where_the_two_figures_differ`, with seed, both values and
    the injected classes in `differing_worlds`.
  - Injected defects whose miss price depends on the choice, and their pricing
    basis: `injected_defects.*`.
  - Committed rows that move, by arm and noise: `committed_rows.*`.
  - The five registered primary contrasts on each figure:
    `hypotheses.*.same_reading_as_registered`. The build fails if one changes
    (`guards`), so the sentence "no registered reading depends on the choice"
    is a condition of the artifact existing, not a transcription.
- **What is not decided.** Which figure the article means. The statute says
  the revenue of the period the bookkeeping refers to; whether that is what
  the company earned or what its defective books state is a legal judgment
  not made here and not reviewed by a tax professional. Neither pricing is
  called correct, the registered rows stay as they are, and the contract is
  not edited.
- **Correction to D110, against its own artifact.** D110 has two bullets
  that cannot both stand. One says the anchor does not hold. A later one
  says "The frozen side of the comparison reproduces the committed clean rows
  (`X1_anchor`); without that the evidence ground would not be read." In
  `results/v3x_seed521/ADOPTION.json`, `retroactive_readings.X1_anchor` is
  false and `decision_by_rule.retroactive_use.on_evidence` is "not
  interpreted". The second sentence is withdrawn. What D110 lists under "on
  evidence" in that bullet (`committed_rows_census`, the direction counts,
  the pre-pass rows) is measured and stays in the artifact, but by the rule
  written before the build it is not a ground for the verdict: the rejection
  of retroactive use rests on D056 alone, as D110's other bullet says. D110
  is not edited; this paragraph is the correction.
- **The cause D110 and D120 left open.** D110 says the cause of the
  unreproduced anchor rows "is not established here". The wave-6 verifier
  established it by replaying seed 658: the adoption script priced its
  rebuilt rows on the post-injection figure, and the committed rows are
  priced on the other. This entry adds a committed check consistent with
  that: the clean rows of that script's arms that move between the two
  figures are, arm by arm and pool by pool, as many as the rows it did not
  reproduce (`seed521_adoption_anchor.*.counts_equal_arm_by_arm`). That is a
  count match, not a replay of that build; the replay is the verifier's and
  is not repeated in the tree.
- **`scripts/v3x_adoption.py` is not changed here.** It is one of the files
  the adoption protocol hashes, and the protocol was committed before the
  build so that the rule could not follow the result. Changing the revenue
  field and rebuilding would make `X1_anchor` true and turn "not interpreted"
  into a reading, after the result was seen. Doing that needs its own dated
  entry that says the hashed file changed and labels the rebuilt readings as
  obtained after the first build; it is left to a lane whose subject is that
  build. Until then `ADOPTION.json` stands as built, and its
  `X1_anchor: false` is read as an input mismatch of that script, not as
  evidence that the registered pool fails to rebuild.
- **What a reader of the README gets.** The 60-second commands score with
  `malha eval`. On a registered world where the figures differ and an arm
  misses a defect priced on revenue, they return a loss that is not the
  committed one. The README now says so.

Not done, and not claimed:

- The legacy pool (generator 2.0; the v2 and v2.1 tables and the legacy rows
  of v2.2). It is priced by the same runner on the same field; its worlds are
  not rebuilt here.
- The v1 tables, which came from `malha rollout` and therefore from the
  other figure. They are not repriced.
- The per-arm loss levels of the v2.2 tables on the second figure. Only the
  five registered primary contrasts are recomputed.
- Any change to the frozen CLI, the frozen loss or the contract.

Tests: `tests/test_posthoc_revenue_base.py` (one test rebuilds the worlds,
about a minute). `make revenue-base-check` fails on drift.

Reversal clause: if a clone does not rebuild the artifact
(`scripts/posthoc_revenue_base.py --check`), the figures and the paper's
sentence are withdrawn for that clone's platform. If a later dated entry
corrects `scripts/v3x_adoption.py` and rebuilds `ADOPTION.json`, the guard on
`seed521_adoption_anchor` is to be re-read against the new file in that
entry. If an owner's dated entry names one figure as the contract's, the
sentence in the paper is replaced by that statement and the registered rows
are still not rewritten. Removing the script, its outputs, the test, the two
Makefile targets, the `\input` line and the sentences in the paper, the
README and `docs/RED-TEAM.md` restores the previous state; no registered
artifact depends on them.

## D126 (wave-7 lane `h5-dateformat-semantic-decomposition`) — POST HOC: the H5 cell is taken apart by defect; the semantic gain is larger in defects than in BRL; the reading "the floor's pattern stops matching" is put against four checks and none contradicts it (2026-12-02)

Post-freeze entry, exploratory, continuing D058, D065 and D086. No frozen file is edited:
nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. `results/v22/episodes_v22.jsonl`,
`registered_analysis.json`, `h5_decomposition.json` and the two files under
`results/v22/posthoc_date_floor/` are read and hashed, not written. No episode
was run, rerun, dropped or rescored, no world was read, and no agent or API was
called. The registered H5 contrast, its interval, its Holm-adjusted p and its
reading are unchanged, and so is every number D058, D065 and D086 reported.
Every reading below is a field of `results/v22/posthoc_h5_depth/h5_depth.json`
(written by `scripts/posthoc_h5_depth.py`); the artifact is cited instead of
the value. If the integration renumbers this entry, the lane name in the
heading is what identifies it, and `DECISION` in the script, the generated
headers and the paper's "(post hoc, D126)" follow the new number.

- **Why.** D058 gave recall per class in counts and the contrast in BRL. D065
  measured a floor that parses the new stamp. D086 matched the margin with a
  guess. Three questions were left that the committed rows can answer: whether
  the agent's semantic gain is the same size in defects and in money; how firm
  the one slice in the agent's favour (the three semantic classes) is; and
  whether the explanation of the registered margin, a stamp pattern that stops
  matching, survives the checks that could contradict it.
- **The ledger.** One entry per injected defect of the H5 cell, with its
  exposure (the loss of missing that defect alone, primary profile) and which
  arm matched it. The script asserts, for the frozen floor, the tolerant floor
  of D065 and the agent, in every world, that the scored loss equals the
  exposure of the unmatched defects plus the rework price of the false
  positives; that the class counts and recovered exposure equal
  `h5_decomposition.json`; and that the recall term plus the false-positive
  term is the registered point (`ledger.checks`). Scoring is
  `build_v2_tables._score_row`, intervals are `build_v22_tables.paired_stats`,
  readings are `build_v22_registered.decide`: one path, the registered one.
- **Counts against prices (`count_vs_price`,
  `within_class_exposure_of_found_defects`).** Over the frozen floor the agent
  gains more semantic defects than date-format defects and much less semantic
  exposure than date-format exposure (`semantic_to_date_ratio`). Its semantic
  recall by exposure is below its recall by count: the class it reads almost
  completely is the cheapest, the two expensive classes are mostly missed, and
  in one of them the defects it found are the smallest of the class. The last
  is one of three looks on a handful of defects; no cause is claimed. This
  reading is against the agent and is stated in the paper: a count of semantic
  defects found overstates the agent's priced value on this slice.
- **The semantic slice, perturbed (`semantic_slice_stress`).** Leaving any one
  world out does not change its reading. One class carries the larger part of
  its point, and a few worlds carry most of the agent's leads. In the six
  registered price cells it never favours the floor and is unresolved in some.
  The slice of D058 charges an arm only for false positives that name a
  semantic class; with every false positive of each arm charged, the slice is
  not resolved at either registered false-positive price. That variant is not
  D058's slice and is not a registered scoring; it is reported because an
  agent cannot be run with its other false positives switched off.
- **The regex reading, stress-tested (`regex_reading_stress`).** Four checks
  that could have contradicted "the floor's pattern stops matching": (1) the
  stamps of the injected defects, read from the committed rows, against the
  pattern quoted from the frozen source (the script stops if that literal is
  no longer in `src/malha/eval/arms.py`; the file is read, never written);
  (2) recall of both arms under both wordings, by count and by exposure;
  (3) the tolerant floor of D065 against the agent, split by whether a world
  holds a date-format defect; (4) a swap curve: the floor's loss is the
  tolerant floor's in k of the date-defect worlds and the frozen floor's in
  the rest, in the two orders that bracket every subset of size k. None
  contradicts the reading. The curve adds one thing D065 could not say: the
  registered reading is lost well before every stamp is parsed
  (`first_k_not_supported`). The agent's semantic recall is also lower under
  the rewording than under the original wording, across different worlds.
- **What this does not show.** It is one cell, clean scans, one agent arm, one
  episode per world. Every cut was chosen after the registered result and
  D058, D065 and D086 were known, so none is a test. The tolerant floor was
  written knowing the stamp format. The wording comparison is across
  different worlds and class mixes and is unpaired. A count of defects is not
  a registered endpoint. No false positive was audited by hand (D064, D116),
  so every false-positive term here is a program's count. Nothing here says
  why the agent missed the expensive semantic defects: no trajectory is
  committed for this cell.
- **Files.** New: `scripts/posthoc_h5_depth.py`;
  `results/v22/posthoc_h5_depth/h5_depth.json` and `SUMMARY.md`;
  `paper/tables/v22_h5_depth_ledger.tex`, `v22_h5_depth_swap.tex`,
  `v22_h5_depth_macros.tex` (macros `\vhd…`, a prefix added to
  `MACRO_PREFIX` of `scripts/paper_preflight.py`, so the preflight checks them); `tests/test_posthoc_h5_depth.py`; Makefile
  targets `h5-depth` and `h5-depth-check`. Changed: `paper/malha.tex` (one
  paragraph after the D086 paragraph of the H5 subsection, two appendix
  tables, two rows of the appendix guide, one `\input`), `README.md`,
  `docs/RED-TEAM.md`, `docs/HANDOFF.md`. The registered H5 paragraph, the
  abstract and the conclusion are not edited. The script has prose guards: a
  rebuild in which a direction the paper states no longer holds stops instead
  of writing.
- **Not done here, left to the integration.** The script is not a step of
  `scripts/rebuild_v22.sh`: adding one changes that file's hash and requires
  `make writers-audit` (D106), a full step-by-step rebuild this lane was told
  not to run. Until it is added, `make h5-depth-check` and the fresh-build
  test in `tests/test_posthoc_h5_depth.py` are what keep the outputs current.
  The PDFs, the arXiv manifest (`scripts/verify_arxiv_package.py`) and the
  paper preflight (`scripts/paper_preflight.py`) were rebuilt for this source;
  the `vhd` prefix was added to the preflight's `MACRO_PREFIX`, which widens
  what it checks. The release indexes and the closing layers (D107) are about
  an earlier source and are stale by construction after any source change;
  this lane does not redo them.

Reversal clause: delete `scripts/posthoc_h5_depth.py`,
`results/v22/posthoc_h5_depth/`, the three `paper/tables/v22_h5_depth_*.tex`
files, `tests/test_posthoc_h5_depth.py` and the two Makefile targets; remove
the paragraph "Counts against prices", the two tables, the two guide rows and
the `\input` from `paper/malha.tex`, and the pointers in `README.md`,
`docs/RED-TEAM.md` and `docs/HANDOFF.md`; rebuild the PDFs. Nothing registered
depends on any of it. If a floor with a second date pattern is registered and
run on a new slice, or the false positives of this cell are audited by hand,
the readings here are replaced by those measurements, not rebuilt.

## D127 (wave-7 lane `hosted-local-skipcount-reconciliation`) — POST HOC: a skip in a receipt is read under a declared cause; the wave-5 local and hosted receipts differ for two causes, neither in the committed contents (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No receipt, closing record or
existing test is changed. No count is stated here; the counts are in
`results/ci/SKIP_RECONCILIATION.md`, which `scripts/skip_reconciliation.py`
writes from the archived receipts and from git.

- **What it answers.** Residual 5 of the wave-5 verifier, repeated as item 5
  of the wave-6 verifier's not-blocking list: the local and the hosted
  closing receipts of wave 5 record different numbers of skipped tests, and
  nothing in the repository said why or whether that matters.
- **Cause, from the receipts.** Each receipt names every skipped test and
  the reason pytest gave. Read that way, the wave-5 receipts differ in two
  tests, for two unrelated causes:
  - `tests/test_fresh_clone_receipt.py::test_committed_record_matches_the_committed_local_receipt`
    skips when `results/ci/fresh_clone_run.json` is not in the tree. The
    record is written about a commit after the run on that commit, so the
    commit the receipts were run on does not have it and the commit after
    it does. The local and the hosted receipts of the same commit both
    record this skip; the hosted receipts of the final push do not. The
    file is under `results/ci/`, which the content hash leaves out, so the
    two commits have one content hash and still differ here.
  - `tests/test_prereg_v3_closure.py::test_dropping_a_finding_is_caught_when_the_file_is_resolvable`
    skips when two files the recorded `prereg-v3` tag reaches are not in
    the object store. They are in a commit that only another public branch
    reaches. The hosted job checks out with `fetch-depth: 0`, which fetches
    every branch; `scripts/fresh_clone_receipt.py` fetches the commit, the
    frozen base and the tags, and that commit is an ancestor of neither.
    Only the local receipt records this skip. This is the whole difference
    between the local and the hosted receipt of the same commit.
- **A correction to how the residual was worded.** The wave-5 report names
  the record test as the extra local skip. The receipts say otherwise: on
  the commit both were run on, the record test is skipped locally and on the
  hosted runner alike, and the test only the local receipt skips is the
  closure test. The record test is what differs between the hosted run on
  that commit and the hosted run on the final push. The report is not in
  this repository and is not edited; the generated file is what holds.
- **What is added.** `scripts/skip_reconciliation.py` (`make skip-reconcile`,
  `skip-reconcile-check`, `skip-explain`) and `tests/test_skip_reconciliation.py`.
  - Every place under `tests/` that can skip is declared with a cause, and
    the scan of `tests/` must equal the declaration both ways. A new skip
    without a cause fails the test suite.
  - Each cause has an axis: the committed contents, a file under
    `results/ci/`, what the clone fetched, or a tool of the machine. Only
    the first is fixed by the content hash a receipt names.
  - Receipts with one content hash are compared test by test. A difference
    under the content axis is a failure. A difference under another axis is
    checked against git where git can decide it (the tree of the commit,
    the workflow file of the commit, the ancestry of the commits the fresh
    clone fetched), and a receipt git contradicts is a failure.
  - `results/ci/SKIP_RECONCILIATION.json` and `.md` are the rendering for
    the archived receipts only. Like `results/ci/INDEX.json` they do not
    depend on HEAD or on the top-level slot. The slot's receipts are
    checked by the same rules where the gate runs and are not rendered.
- **What it does not show.** A skip is a check that did not run in that
  receipt; nothing here says it would have passed. The hosted rows rest on
  the workflow file and on the public ref the closure names; the remote is
  not read. Which tags a clone holds is not evaluated. Causes on the machine
  axis have no evidence rule: the declared cause is the only explanation.
  The local fresh clone still skips the closure test; this entry makes that
  readable and does not change what the clone fetches.
- **For a later wave.** When a wave's receipts are copied to
  `results/ci/<wave>/`, run `make skip-reconcile` and commit the two files
  with the archive; the test fails until then. Both are under `results/ci/`
  and do not move the content hash.
- **Not rebuilt in this lane.** This entry moves the decision range the
  paper prints. `paper/tables/provenance_macros.tex` and
  `results/provenance/tag_statement.json` are regenerated; the PDFs, the
  arXiv manifest, the paper preflight and the release indexes are not, and
  are stale on this branch until the integration rebuilds them. The full
  test suite and `make validate` were not run on this branch.

Reversal clause: remove `scripts/skip_reconciliation.py`,
`tests/test_skip_reconciliation.py`, the two files under `results/ci/`, the
three Makefile targets and the section of `docs/CI-COVERAGE.md`. No receipt,
record or registered artifact depends on them. If a later entry makes the
fresh clone fetch every public branch, the cause `closure_object_not_fetched`
stays declared for shallow or partial clones and the rendering changes only
for receipts written after that.

## D128 (wave-7 lane `frontier-quota-measurement-hardening`) — POST HOC: still no open cell advanced, the weekly window is still closed; the guard now tells an overloaded service from a closed window inside a run, journals each refusal, keeps the provider's `retry-after`, can wait a bounded time, and the ledger states the resume order and what raw material stands behind each post hoc row (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited and no file under `results/v22/glm_agent_shards`,
`results/v22/frontier_shards` or `results/v22/vlm_ocr_shards` is written. No
episode row, transcript or usage row was added anywhere, so no count, score,
contrast, registered reading, table, macro or sentence of the paper or the
README changes. Numbers are not repeated here; they are in the generated
files named below.

- **What was asked of the provider, with the credential already present in
  the environment** (never printed or written). One invocation of
  `scripts/v22_missing_cells.py window --probe` for every open cell: one
  1-token request to each of the two model routes. Both were refused with
  HTTP 429 and a message naming the weekly usage limit. The two
  `window_probe` rows are in `results/v22/missing_cells/run_journal.jsonl`.
  They were written from the working tree of this lane before its first
  commit, so the `head` they carry is the wave-6 integrated head, not the
  commit that holds the code that sent them. No response body was stored.
- **Consequence, stated as it is.** The lane's task was the measurement
  operations around the incomplete frontier cells, not a new reading. It
  advanced no cell. `agent_v2_ledger+deepseek` and `agent_v2_sql+deepseek`
  stand where D105 left them, the legacy-pool hybrid cell stays blocked, and
  `docs/V22_MISSING_CELLS_FRONTIER.md` still draws no reading. No pool was
  regenerated and no runner was launched.
- **One thing the probe showed that the tree did not hold before.** The
  refusal carries a `retry-after` header in seconds. Earlier probes dropped
  every header, so the reset was known only to the hour the message shows.
  The probe now keeps `retry-after` and `ratelimit-*` headers, and only
  values that are short and made of digits, letters and date punctuation;
  every other header is dropped. `window_state` uses the header only when it
  is a whole number of seconds inside the interval the message states, and
  then gives the reset as that value give or take sixty seconds. The sixty
  seconds are a convention for the unmeasured delay between the response and
  the journal timestamp, not a measurement. A header that disagrees with the
  message is not used and is counted
  (`provider_window_state.probe_statements_by_retry_after` in
  `results/v22/missing_cells/PLAN.json`). The interval is still the
  provider's statement at a past moment: the allowance can be changed on the
  account, and one response is one observation of how the header behaves.
- **Guard changes** (`scripts/v22_missing_cells.py`,
  `scripts/v22_missing_cells_cloud.sh`; tests in
  `tests/test_v22_missing_cells_quota.py` and one added test in
  `tests/test_v22_missing_cells_e2e.py`; no model call in any test).
  - *429 journalling.* Every batch row now lists the provider error rows of
    its launch (`new_refusals`): which unit, when, the runner's error kind,
    and the class the guard gives the message (`usage_window`, `overloaded`,
    `rate_limited`, or `not_429`), with the window name and the stated time
    to reset when the provider gave them. The message itself is not copied;
    it embeds an account identifier. `journal` counts refusals by class per
    invocation.
  - *Overloaded service inside a run.* D104 and D118 left this open: the
    unchanged runner files every 429 as `quota` and the guard stopped the
    lane on it. After a launch that ended that way, when no refused row of
    the launch names a usage window, the guard now sends one 1-token request
    and launches again only if it is answered. At most `--overload-rechecks`
    such requests per invocation (default two; zero restores the earlier
    stop). A refusal that names a window is never asked about again. Each
    recheck is a `quota_recheck` journal row with its answer. Two launches in
    a row without a successful unit still end the shard as `stalled`, so an
    answered recheck cannot become a loop. `--no-probe` sends nothing and so
    rechecks nothing.
  - *Bounded wait.* `window --wait-max-min M` reads the last committed
    statement first. While it says the window stays closed for more than M
    minutes, nothing is sent and the exit is 75. Otherwise the command sleeps
    once until the later bound of the stated reset and then goes on (and
    asks, with `--probe`). The wrapper passes `WINDOW_WAIT_MAX_MIN` to its
    probe step. Without the flag the behaviour is that of D118. The rule
    "stops, never loops" stands: this is one sleep with a stated bound.
  - *Resume schedule.* `PLAN.json` gains `resume_schedule` and
    `docs/V22_MISSING_CELLS.md` the section "When and how to resume": the
    stated reset interval, each open cell with how the journal says it last
    stopped, the cell `prepare` cannot rebuild marked as blocked, runs with
    no `end` row, and the one wrapper command. It is a function of committed
    files and reads no clock. The order is the ledger's order; it ranks
    nothing.
  - *Raw material behind the post hoc rows.* `PLAN.json` gains
    `transcript_provenance` and the document the section "Raw material
    behind the post hoc rows"; `provenance` prints it, and `provenance
    --verify-local` compares the trajectory files on a machine with the
    committed digests and exits 1 when one differs.
- **What the provenance count says, unflattering part first.** No successful
  post hoc agent row has a committed trajectory digest. All of them were
  drawn before D118 added the sidecar, and D118 already recorded that their
  trajectories are not on the shared machine. This entry repairs nothing
  there; it makes the gap a counted line of the ledger instead of a sentence.
  Every successful post hoc transcript request has a committed transcript
  with the same image hash. The counts are in `transcript_provenance`.
- **Not exercised against the provider.** The overload recheck and the wait
  were run only against stub launchers, stub probes and an injected clock.
  The window was closed for the whole lane, so neither has met a real
  overloaded response or a real reset.
- **Validation of this lane, stated as it is.** Run at the head, one file at
  a time: `tests/test_v22_missing_cells_quota.py`,
  `tests/test_v22_missing_cells.py`, `tests/test_v22_missing_cells_e2e.py`,
  `tests/test_v22_missing_cells_measured.py`,
  `tests/test_v22_missing_cells_backtest.py`,
  `tests/test_v22_frontier_posthoc.py`,
  `tests/test_provenance_consistency.py`, `tests/test_framing_precision.py`;
  `ruff` on the changed files; `plan --check` and `journal --check`;
  `scripts/scrub_provider_ids.py --check` and `scripts/release_gate.py keys`.
  `scripts/frozen_base.py gate` reports the frozen paths identical to the
  previous integrated head and exits non-zero for a reason outside this lane:
  the record of bases has not been advanced to the wave-6 head. The full test suite, `make validate`
  and the CI tiers were not run: the machine is shared and the lane's
  instructions leave broad validation to the integration. The wave-6
  verifier's blocking findings (the stale cross-gzip receipt, the unclosed
  head, the contradiction inside D110) are outside this lane and are not
  touched by it.
- **Left for the integration.** `PLAN.json`, `docs/V22_MISSING_CELLS.md` and
  the journal changed, so the release indexes, the paper preflight, the
  cross-gzip receipt and the CI receipts must be rebuilt in the order of
  D107. This entry moves the decision-range macro (D073); the macro was
  regenerated here, the PDFs and the arXiv manifest were not. Sibling lanes
  of this wave may also have numbered an entry D128; the integration
  renumbers.
- **Still open.** Everything D105 and D118 listed. The same wrapper command
  resumes after the reset.

Reversal clause: revert `scripts/v22_missing_cells.py` and
`scripts/v22_missing_cells_cloud.sh` to their D118 state, delete
`tests/test_v22_missing_cells_quota.py` and the last test of
`tests/test_v22_missing_cells_e2e.py`, and rerun
`scripts/v22_missing_cells.py plan`; the ledger then reads as D118 left it,
with the reset interval again at the hour resolution of the message. The two
`window_probe` rows of this entry stay in the journal as a record that the
requests were made; the D118 code ignores their `probe_rate_headers` field.
`--overload-rechecks 0` alone restores the earlier stop on every 429 without
reverting anything.

## D129 (wave-7 lane `hf-release-candidate-closure`) — the two stale-state rows D114 left open are refused before a write; no command of the builder uploads from a head that is not closed; a read-only comparison of the public remotes with the committed plan; order checks in the independent audit (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; counts,
hashes and observations are in `results/release/hf_offline_proof.json` and its rendering. Nothing was tagged, deposited, submitted or opened as a
pull request, and **nothing was uploaded**: this machine holds no Hugging
Face credential.

Context. D114 left two rows as `not_caught` (`stale_v21_tag`,
`truncated_listing`) because closing them means editing
`scripts/build_hf_artifacts.py`, a builder whose hash the D089 receipt and
the D114 receipt name, and its reversal clause says what follows if they are
closed. D113 left one bypass for the same reason: the builder's own `publish
--allow-stale`, called by hand with a token, did not ask whether the head is
closed. This entry edits the builder once and for all three.

- **Listing read twice.** `remote_state` compares the paged tree with the
  file list of the repository info, and the head of the info with the head
  of the refs. The plan blocks when the two listings do not name the same
  files, when the info carries no file list (absent is not agreement), and
  when the two heads differ. The plan records the comparison as
  `remote.listing_check`.
- **A `v2.1` tag behind the head.** The plan blocks when the tag `v2.1`
  exists, is not at the remote head, and nothing of this release is on the
  remote. After the plan's own upload the tag is behind the head by design
  and the check does not ask (control row `v21_tag_kept_after_own_upload`).
- **No upload from an open head.** The builder's `publish` and its `upload
  --execute` on the command line call `check` of
  `scripts/release_ordering.py` as the last thing before an upload.
  `--allow-stale` skips the first reading of freshness and never this one. A
  dry run is not gated, and the answer without a credential is exit 3 as
  before. Calling the pinned CLI by hand, or `cmd_upload` from Python, is
  outside every check; `docs/RELEASE_ORDERING.md` says so.
- **Index layer.** `scripts/release_ordering.py` refuses a committed plan
  whose reading of the remote carries no `listing_check` (written by the
  earlier builder) or one that did not pass. A plan from before this entry
  therefore does not close the index layer; `make release-refresh` writes a
  new one.
- **Attack rows.** `stale_v21_tag` and `truncated_listing` change class to
  `caught_before_write`, each with the dry run's blocker and a refused
  `--execute` that starts no CLI call and leaves the modelled hub as it
  was. Two rows are added for the other two refusals
  (`info_without_file_list`, `head_moves_during_read`) and one control. Two
  rows are added as `not_caught`, the states the new checks cannot tell
  apart: `listing_short_in_both_reads` (both listings are answers of one
  hub) and `v21_tag_made_after_the_head_moved` (a tag at the head is taken
  as the freeze; what v2.1 held is not known to the plan). `check` fails if
  either is dropped.
- **Order.** The independent audit gains three checks: the root
  `SHA256SUMS` and `FILES.sha256` are in byte order of path and name no
  path twice; `release/SHA256SUMS` names no path twice and lists the
  archives in the order `RELEASE.json` states; the JSON index files equal
  their own sorted-key serialisation. Written first as one check that
  required every list to be sorted by path, it failed on
  `release/SHA256SUMS`, which follows the builder's fixed bundle order and
  is not sorted; the check now says what the order is instead. The order of
  bundle members was already checked by D114.
- **`scripts/hf_remote_compare.py`, `make hf-remote-compare`.** Reads the
  dataset repository and the source repository again with the builder's own
  functions and no token, and compares with the committed
  `REMOTE_STATE.json` and plan: head, tags and their targets, paths by
  name, the release's own entries by content id, visibility, the
  reachability of the source commit. Exit 0 unchanged, 1 moved, 2 not read
  or a listing that did not pass its check (never reported as unchanged).
  It writes nothing unless `--json FILE` is given and its output is not
  committed: it is an observation at the moment it runs, and a committed
  copy would be a second, older plan.
- **Operator steps.** `docs/HF_OFFLINE_PROOF.md` named `dist/hf-roundtrip`
  for the audit of the downloaded copy; the plan's last step downloads to
  `dist/hf/hf-roundtrip`. The path is now derived from the builder's
  constant and tested. `docs/RELEASE_ORDERING.md` has step 6 command by
  command, with the two checks an operator still makes by eye.
- **Receipts and order.** The builder changed, so the D089 receipt, the D114
  receipt and both indexes are stale by their own checks. In this lane only
  the D114 receipt was measured again with the new builder (`make
  hf-offline-proof`, committed after this entry). `make release-refresh` was
  started and stopped before it wrote anything; `make hf-cross-gzip` was not
  run. So at the head of this lane the committed indexes and plan are the
  ones of the earlier builder, `make hf-cross-gzip-check` fails on the
  builder's hash, and `make release-order-check` and the test that runs it
  fail on the plan without a `listing_check` and on the cross-gzip receipt.
  The order of D107 from `make release-refresh` on is left to the
  integration. The paper preflight, the CI receipts and the closure record
  were not redone either (next paragraph).

What this does not show, and what was not run. The hub in the rows is a
model and the CLI a stand-in, as in D114; no row says what the real hub
answers. That the repository info of the real hub lists every file is an
assumption the plan tests on each read against the paged tree and cannot
test further; no plan written by the new builder is committed yet; the first one
(`release/hf-v2.2/UPLOAD_PLAN.json` after `make release-refresh`) will
record what the two listings said, and `make hf-remote-compare` prints it. No
command of the plan has been accepted by the real hub. The head of this
lane is not closed under D107: `make release-order` does not say `closed`,
no CI receipt is about it, and the full test suite was not run in the lane
(focused test files only: `tests/test_hf_artifacts.py`,
`tests/test_hf_offline_proof.py`, `tests/test_release_ordering.py`,
`tests/test_hf_remote_compare.py`). The decision range and tag statement
were regenerated for this entry (D073); the PDFs, the arXiv manifest and
the paper preflight were not rebuilt in this lane, so the tests that
compare them with the source fail here until the integration rebuilds them
once for all entries of the wave. No cross-gzip build was made with the new builder.

Reversal clause: revert the commit that edits
`scripts/build_hf_artifacts.py`, `scripts/release_ordering.py`,
`scripts/hf_offline_proof.py` and their tests, delete
`scripts/hf_remote_compare.py`, `tests/test_hf_remote_compare.py` and the
`hf-remote-compare` target, and redo the receipts and indexes in the order
of D107; the two rows then read `not_caught` again as D114 left them. D079,
D089, D095, D107, D113 and D114 are otherwise unaffected.

## D130 — wave-7 integration: eight lanes merged, entries renumbered, the wave-6 verifier's blocking findings answered (2026-12-02)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`). The integration ran no agent
episode and rescored none; no registered point, interval, decision or status
changes. Numbers are not repeated here. Nothing was tagged, uploaded,
deposited, submitted or opened as a pull request. What was validated on the
integrated tree, and what was not, is in `docs/W7_INTEGRATION_REPORT.md` and
in the files under `results/ci/`; the outcome of the closing run is in
`results/ci/W7_CLOSING.md` and `results/ci/RELEASE_CLOSURE.md`, not here.

- **What was merged.** As merge commits on `hillclimb/w7-integrated-malha`,
  each from the wave-6 head (`771203d0`), in this order:
  `seed521-adoption-postanchor`, `d110-anchor-contradiction-correction`,
  `anchor-revenue-field-rootcause`, `adversarial-paper-provenance-review`,
  `h5-dateformat-semantic-decomposition`,
  `hosted-local-skipcount-reconciliation`,
  `frontier-quota-measurement-hardening`, `hf-release-candidate-closure`.
- **What was not merged.** `fp-blind-review-dryrun`: its committed record
  says the dry run did not pass, it adds no test, target or entry, and its
  own report calls it partial and not a checkpoint. `release-order-w6-closure`: it
  rewrote the layer files of D107 for its own head; every merge above
  changes what those files are built from, so they are rebuilt once at the
  integrated head and the lane's copies are not taken. Its remark that the
  wave-6 closing record was never written is used below.
- **Renumbering.** Seven lanes appended an entry numbered D121; one of them
  also wrote D122. By the D067 rule the entries are numbered in merge order
  and a lane whose committed, hashed files carry the number keeps it:
  `seed521-adoption-postanchor` merged the wave-6 branch
  `seed521-overlay-implementation` as D121 and wrote D122, and its protocol
  files name both, so it was merged first and unchanged. The others are D123
  (`d110-anchor-contradiction-correction`), D124
  (`anchor-revenue-field-rootcause`), D125
  (`adversarial-paper-provenance-review`), D126
  (`h5-dateformat-semantic-decomposition`), D127
  (`hosted-local-skipcount-reconciliation`), D128
  (`frontier-quota-measurement-hardening`) and D129
  (`hf-release-candidate-closure`). Each was renumbered on a preparation
  commit before its merge, in the entry and in every file of the lane that
  states the number; generated files that state it were then rebuilt by the
  lane's own script on the merged tree. No entry merged before wave 7 was
  renumbered. Section 8 of `docs/V3X_SEED521_ADOPTION.md` as the D123 lane
  wrote it is section 10 here, after the two sections D122 added.
- **Wave-6 verifier, blocking finding 3 (D110 contradicts its artifact).**
  Answered by dated entries, as the verifier asked: D123 and D125 each
  withdraw the same sentence of D110 against
  `results/v3x_seed521/ADOPTION.json`. They were written independently and
  say the same thing; read them as one withdrawal. D110 and D120 are not
  edited. The cause D120 called "not established" is given three times and
  the three agree: D122 (the rule read again with the runner's revenue
  input), D123 (`results/v3x_seed521/ANCHOR_CAUSE.json`) and D124
  (`results/v22_revenue_field/`). D124 and D125 count the committed rows of
  the confirmatory design differently because they read different files
  (D124 reads the frontier row file as well); the rows that move are the
  same rows in both.
- **Wave-6 verifier, blocking finding 1 (suite red at the pushed head).**
  The failing test reads the layer files of D107, which at the wave-6 head
  were measured from an earlier commit. They are rebuilt here in the D107
  order after the last source commit. No test was removed or loosened for
  it.
- **Wave-6 verifier, blocking finding 2 (head not closed; no receipt; no
  wave-6 record).** `results/ci/W6_CLOSING.md` was never written and no
  receipt exists for the wave-6 head. By the rule of `results/ci/README.md`
  a missing receipt is not added afterwards, so wave 6 has no record and
  gets none. The open entry of `results/ci/closing_record.py` is now wave 7
  (`--wave w7`, `results/ci/W7_CLOSING.md`); the slot it overwrites held
  byte copies of the wave-5 files already archived under `results/ci/w5/`.
  The sentence of D120 that points to `results/ci/W6_CLOSING.md` points to
  a file that does not exist. Whether the wave-7 head is closed is what
  `make release-order` and `make release-closure-check` print at that head.
- **Frozen-base record advanced.** `results/provenance/frozen_bases.json`
  ended at wave 5, and D111's gate reports that as stale at any descendant
  of the wave-6 head (it did, on the hosted run of a wave-7 lane).
  `scripts/frozen_base.py advance` appended the wave-6 head. The frozen
  paths are identical between the two heads.
- **One test made deterministic, not loosened.**
  `tests/test_v22_missing_cells_e2e.py::test_closed_window_is_met_before_any_pool_is_built_and_costs_one_request`
  compares two journal timestamps of one-second resolution strictly and
  failed once on a hosted runner when both fell in one second. The test now
  waits out the second between its two runs. No assertion changed, and
  `scripts/v22_missing_cells.py` is not changed for it: a probe answered in
  the same second as the refusal still reads as not later, which is the
  conservative reading.
- **One test constant renamed.** `tests/test_receipt_archive.py` used `w7`
  as its example of a wave the closing-record script does not know. It now
  uses another name. Every assertion about an archived wave is unchanged.
- **Skip sites of one lane declared in another's list.** D127 requires
  every skip under `tests/` to be declared with a cause in
  `scripts/skip_reconciliation.py`. The tests of the D121/D122 lane hold
  six skips the D127 lane could not have seen. They are declared here: five
  under causes D127 already has, one under a cause added for it
  (`artifact_names_no_case`, on the content axis, so it cannot differ
  between two receipts of one content hash). The check was not relaxed.
- **Two prefixes in one pattern.** D125 and D126 each added a macro prefix
  to `MACRO_PREFIX` of `scripts/paper_preflight.py`; the merged pattern
  holds both.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs, the arXiv manifest, the paper preflight, the
  release indexes, the cross-gzip receipt, and every generated file of a
  merged lane that hashes a file another lane changed.
- **Not done.** The `prereg-v3` tag is not pushed. Nothing is on Hugging
  Face (D129 uploads nothing). No human false-positive verdict exists. No
  open frontier cell was advanced (D128). The seed-521 design is not
  adopted (D121, D122). The contract and the runner still name different
  revenue fields; neither is called correct and neither is edited (D124,
  D125).

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. To withdraw the integration's own additions, revert
the commit that advances `results/provenance/frozen_bases.json` (the gate
then reports the record stale again), the commit that adds the wait to the
end-to-end test, and the wave-7 entry of `results/ci/closing_record.py` with
its test change (the open entry is then wave 6 again and
`results/ci/W7_CLOSING.md` is removed with it). If D123 and D125 are ever
found to disagree about D110, D123 is the reading of record, because its
artifact is checked by a test, and the disagreeing part of D125 is withdrawn
by a dated entry.

## D131 (wave-8 lane `h5-depth-rebuild-integration`) — POST HOC: the D126 script becomes a step of the governed rebuild; the writers report is rerun for the new step list; a read-only check holds the chain from the committed rows to the three paper tables (2026-12-02)

Post-freeze entry, exploratory, closing the item D126 left to the integration
("Not done here") and the wave-7 verifier listed as not blocking (item 6: the
script is not a step of `scripts/rebuild_v22.sh`). No frozen file is edited:
nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. D126 is not edited. No episode
was run, rerun, dropped or rescored, no world was read, and no agent or API
was called. No reading changes: the five outputs of
`scripts/posthoc_h5_depth.py` are the bytes D126 committed, and the script is
not edited. This entry carries no result figure; what it states about the
tree is a field of `results/v22/WRITERS.json` or the output of
`scripts/check_h5_depth_chain.py`. If the integration renumbers this entry,
the lane name in the heading identifies it, and `DECISION` in the check
script, the Makefile help line and the comment in the rebuild script follow
the new number.

- **Why.** Since D126 the decomposition of the H5 cell by defect, three paper
  tables and a block of macros were kept current only by the script's own
  `--check` and one test. `make repro-v22` did not run it and
  `results/v22/WRITERS.json` (D106) did not know its five files, so the one
  command a reader is told rebuilds every v2.2 table did not rebuild these,
  and the report that says which step writes which file was silent about
  them by construction ("it says nothing about a script the rebuild does not
  run").
- **The step.** `scripts/rebuild_v22.sh` runs `scripts/posthoc_h5_depth.py`
  after `scripts/posthoc_art12_reading.py` and before
  `scripts/build_v22_posthoc_digest.py`. It reads
  `results/v22/registered_analysis.json`, `results/v22/h5_decomposition.json`
  and `results/v22/posthoc_date_floor/date_floor_counterfactual.json`, which
  `scripts/build_v22_registered.py`, `scripts/build_v22_h5.py` and
  `scripts/posthoc_date_floor.py build` write earlier in the same script, and
  two files of committed rows. No later step reads what it writes; the
  digest (D072) does not carry D126 and is not changed here.
- **The writers report, rerun.** A new step changes the hash of the rebuild
  script, so the committed report was about another script.
  `make writers-audit` was run once on this tree (one process; every step
  alone, in order, in a scratch copy) and `results/v22/WRITERS.json` is its
  output. The report's own fields say how many steps ran, that the new step
  is the one writer of its five files and leaves the committed bytes, and
  that no file differs after any step. `STAGED` in
  `scripts/audit_v22_writers.py` is still empty and the script is not edited.
- **One input has no writer in the rebuild, and that is declared.**
  `results/v22/posthoc_date_floor/episodes_date_floor.jsonl` holds the rows
  of the date-tolerant floor (D065). `scripts/posthoc_date_floor.py run`
  wrote them from the scratch pool; the rebuild runs only `build`. They are
  committed rows, as the episode shards are, and the rebuild cannot
  regenerate them without the pool. `COMMITTED_ROWS` in the check script
  names the file with this reason; an input no step writes that is not named
  there fails the check.
- **The chain check.** `scripts/check_h5_depth_chain.py`
  (`make h5-depth-chain-check`) writes nothing and runs no rebuild step. It
  fails unless: the script is one step of the rebuild and takes no argument
  (a `--check` step would verify and not write); every input the committed
  artifact names has the sha256 the artifact recorded, and the names are the
  paths the script reads; every input a step writes is written before this
  step and by no later step; the writers report is about the current rebuild
  script, reads ok, and gives each of the five outputs to this script alone;
  and `paper/malha.tex` reads the three tables. With `REBUILD=1` it also runs
  the script's `--check`. `tests/test_h5_depth_rebuild_chain.py` holds the
  committed tree to the check and breaks each link in a scratch copy to see
  the check fail.
- **End to end, as it now stands.** From a clone: `make repro-v22` runs the
  step and fails on any byte it changes; `make writers-check` runs it alone
  after its predecessors and fails if a file is left short of the committed
  one; `make h5-depth-check` rebuilds the five outputs in memory and
  compares; `make h5-depth-chain-check` holds the order and the input
  hashes. The first two are not part of `make validate`; the last two are
  held by the test suite.
- **What this does not show.** It adds no measurement. One audit run on one
  machine, as D106 says of every writers report. The check reads the
  writers report and does not rerun it, so it trusts that report for which
  step writes what; `make writers-check` is the command that does not.
  The declared rows remain a file the rebuild takes as given. That the step
  is governed says nothing about the readings of D126, which stay post hoc
  with every limit D126 lists.
- **Files.** New: `scripts/check_h5_depth_chain.py`,
  `tests/test_h5_depth_rebuild_chain.py`, Makefile target
  `h5-depth-chain-check`. Changed: `scripts/rebuild_v22.sh` (one step and
  its comment), `results/v22/WRITERS.json` (rerun), `docs/HANDOFF.md` (the
  sentence that said the script was not a step), `docs/REPRODUCTION.md` (one
  row).
- **Not done here, left to the integration.** `make repro-v22` and
  `make writers-check` were not run in this lane beyond the one audit run
  above; the worker phase was told to run no broad validation. This entry
  moves the last decision number, so the decision-range macro
  (`paper/tables/provenance_macros.tex`), `results/provenance/tag_statement.json`,
  both PDFs, the arXiv manifest and the paper preflight are stale until the
  integration rebuilds them once, as D130 did; no lane rebuilds them. The
  release indexes and the closing layers (D107) are about an earlier source
  and are stale by construction after any source change.

Reversal clause: remove the step and its comment from
`scripts/rebuild_v22.sh`, rerun `make writers-audit` and commit
`results/v22/WRITERS.json`; delete `scripts/check_h5_depth_chain.py`,
`tests/test_h5_depth_rebuild_chain.py` and the Makefile target; restore the
sentence in `docs/HANDOFF.md` and drop the row in `docs/REPRODUCTION.md`. The
outputs of D126 do not change either way, and `make h5-depth-check` with the
fresh-build test of `tests/test_posthoc_h5_depth.py` is again what keeps
them current. If a later step comes to read an output of this one, or the
date-tolerant rows are regenerated from a pool, the order and
`COMMITTED_ROWS` are changed by a dated entry, not by editing this one.

## D132 (wave-8 lane `release-order-rejected-audit`) — POST HOC: the rejected wave-7 lane `release-order-w6-closure` is read again; its files are rejected again on computed grounds; one idea of it is taken in another form: the open closing record types nothing about who wrote it (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here; counts,
digests and blob ids are in
`results/audit/rejected_lanes/release-order-w6-closure.json` and its
rendering beside it. Nothing was tagged, deposited, submitted, uploaded or
opened as a pull request. No receipt was written, no closing record was
written, and the wave-7 head is not closed by this entry: D107 at that head
is still open in its last step, as the wave-7 verifier found.

Context. The wave-7 integration did not merge
`hillclimb/w7/malha-release-order-w6-closure` (`e5a633fc`). D130 and
`docs/W7_INTEGRATION_REPORT.md` give the reason in prose: the lane rebuilt
the D107 layer files for its own head and stopped before the receipts. The
wave-7 verifier called the rejection sound. This lane asks what the branch
holds that the integrated head does not, and whether any of it should be
taken.

What git decides (`scripts/rejected_lane_audit.py`, the two files under
`results/audit/rejected_lanes/`):

- The lane changed no path outside the D107 layers: its source digest
  equals that of its branch point, the wave-6 head. It added no source, no
  test and no gate.
- Every path it changed has other, later bytes at the wave-7 integrated
  head. No generated file was taken from it and none of its rebuilds is
  missing at that head. Each generated copy of the lane names the wave-6
  head as its source commit where the file names one; no copy at the
  integrated head does. The integrated head changed the source after the
  branch point, so the lane's copies describe a tree that no longer exists
  as a head. Taking them would break the index layer of D107.
- One changed path is code: `results/ci/closing_record.py`. None of the
  lines the lane added to it is at the integrated head.

The reading of that one file, which is not computed. The lane's commit
changed three things in the wave-6 entry of the script:

1. A header that names the lane as the author of a wave-6 record. Rejected
   again, for a stronger reason than in D130: no wave-6 record exists or
   will (D130; a missing receipt is not added afterwards), and the entry it
   edits is gone from the script.
2. A sentence computed from the layers of `scripts/release_ordering.py`:
   whether the tree the record is rendered on has the source of the
   integrated head. The idea is sound and nothing at the integrated head
   does it. The lane's form of it is not taken: it imports
   `scripts/release_ordering.py` from a script documented to load
   `scripts/ci_validate.py` only, and `tests/test_receipt_archive.py` runs
   that script in a checkout that holds `results/ci/` and that one file.
   Rendering the lane's wave-6 record there fails on the import. This was
   run once by hand in a scratch checkout of `e5a633fc`; the property is
   held for the script as it is now by a test (below).
3. A bullet that a receipt marked `stale` is a leftover of an earlier
   closing run. Sound, but the lane typed where the leftover's bytes are
   archived.

What is taken, rewritten (`results/ci/closing_record.py`, under
`results/ci/` only):

- The wave-7 header said the record "was written by the wave-7 integration,
  in the commit that adds the receipts". The wave-7 head was pushed without
  a record, as the wave-6 head was, so that sentence is false in any record
  written now. It is removed. In its place the header says what git says
  where the record is rendered: whether the pushed integrated head
  (`PUSHED_HEAD`) contained the record; how many receipts were in the slot
  at that commit and how many were about its contents; and whether the tree
  the record is rendered on differs from that commit under `results/ci/`
  only, with the differing paths named when it does not. It names no author.
  When the pushed head is not in the clone it says that nothing could be
  computed.
- The comparison is by the content hash of `scripts/ci_validate.py` (the
  tree without `results/ci/`), which is what a receipt names, and not by
  the D107 source digest. The script still loads that one file only.
- A receipt in the open slot that names other contents than the tree gets
  one bullet. Whether an archive directory holds a file with the same bytes
  is compared, and the file is named or said to be absent.
- The archived records are not touched: `closing_record.py --check` and
  `--wave w4 --check` give the same bytes as before, and
  `tests/test_receipt_archive.py` passes unchanged.

Tests. `tests/test_closing_record_pushed_head.py` builds a small repository
holding `results/ci/` and `scripts/ci_validate.py` and covers: the pushed
head without a record, a slot closed by a commit under `results/ci/` only,
a source change after the push, a tree that does not descend from the
pushed head, a pushed head absent from the clone, a pushed head that held
its record, the leftover bullet with and without an archived copy, and that
the committed script types no author and loads one script.
`tests/test_rejected_lane_audit.py` covers the three fates, a lane that did
change source, a missing commit, and that the output depends on the three
commits only. Neither file has a skip.

What this does not show.

- The audit decides bytes, not worth. "No line of the lane is at the head"
  is a statement about text; the reading above is one person's reading of
  one diff.
- `scripts/rejected_lane_audit.py --check` needs the lane's head, which is
  on its own branch and is not an ancestor of any integrated head. In a
  clone without it the check says so and exits 3. It is not a step of
  `make validate` or of any CI tier, and no Makefile target is added.
- `PUSHED_HEAD` is a commit id typed in the script, as `W4_HEAD` and
  `W5_RECEIPT_COMMIT` are. The script cannot know that it is what was
  pushed; the wave-7 verifier's report is the evidence for that.
- A wave-7 record rendered by the earlier script carries the removed
  sentence and is stale against this one. Re-rendering it changes
  `results/ci/` only and does not restart the D107 order.
- This entry adds a source path (scripts, tests, this file), so the layer
  files at this lane's head are stale by D107, and the decision-range macro
  of the paper does not name this entry. Both are rebuilt by the
  integration, not here.

Reversal clause: revert the commit that changes
`results/ci/closing_record.py` and adds
`tests/test_closing_record_pushed_head.py`; the wave-7 header then carries
the typed sentence again and a record rendered at that point has to be
checked against it by hand. Revert the commit that adds
`scripts/rejected_lane_audit.py`, its test and the two files under
`results/audit/rejected_lanes/` to withdraw the audit; the rejection of the
lane then rests on D130 alone, which stands either way. If the lane's
branch is deleted from the remote the audit can no longer be recomputed and
its two files stay as a record of what was computed on 2026-12-02.

## D133 (wave-8 lane `d107-closure-automation`) — the D107 closing order as one resumable command with refusals; wave 8 opened beside wave 7 in the closing record; one path-reading defect of `release_ordering.py` repaired (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored and no registered point,
interval, decision or status changes. No number is repeated here. Nothing
was tagged, deposited, submitted, uploaded or opened as a pull request.

**This entry closes no head.** No receipt was written, fetched or committed
by this lane, `results/ci/W7_CLOSING.md` and `results/ci/W8_CLOSING.md` do
not exist, and `make release-closure-check` is as red at this commit as the
wave-7 verifier found it. The closing run of a head is made at that head, by
the integration. This entry adds the tool it is made with.

Context. The wave-6 and the wave-7 verifier each reported the same blocking
finding: the integrated head was pushed with steps 1 to 3 of
`docs/RELEASE_ORDERING.md` walked and steps 4 and 5 not. The steps left are
commands in a fixed order, one of which runs the whole suite in a fresh
clone and one of which waits for a hosted run; twice the sequence was not
finished before the push.

What is added.

- **`results/ci/closure_runbook.py`** (`make closure-plan`, `closure-run`,
  `closure-verify`). The order as a program: a fixed list of steps, each "done" by what
  `scripts/release_ordering.py`, `scripts/ci_validate.py` and
  `scripts/fresh_clone_receipt.py` already say of the tree. It keeps no
  state file, so an interrupted call is continued by calling again. Without
  `--apply` it runs, writes and commits nothing. With it, each step is one
  commit of that step's paths only. It adds no check and relaxes none; the
  verdict for a head is still `make release-order`.
- **Refusals**, each with a test named `test_negative_control_*` in
  `tests/test_closure_runbook.py`: an unknown or archived wave, or another
  branch; a change outside the next step's paths; a slot receipt whose only
  copy would be overwritten; a failed command; a command that writes outside
  its layer; a closing record that says no; red, stale or absent receipts; a
  source change after the receipts. Blocks, which a later call gets past: no
  push without `--push`, no `GITHUB_TOKEN`, a hosted run still in progress.
- **Wave 8 in `results/ci/closing_record.py`**, open beside wave 7, with a
  header that names no report and no decision entry it cannot know, and that
  computes which earlier waves have no record. The wave-7 header no longer
  says the wave-7 integration wrote the record, because it did not.
- **`scripts/release_ordering.py`, `dirty()`**: it read `git status` through
  a helper that strips the output, so a first line that begins with a space
  lost the first character of its path. `scripts/ci_validate.py` had the
  same defect and was repaired earlier. The effect here was that
  `make release-close`, called again while a rewritten closure record was
  uncommitted, did not recognise its own file and refused. No verdict of a
  clean tree changes. Test: `test_the_first_dirty_path_is_read_whole`.

What this is not. The tests replace every command of the order by a function
that writes what the command writes, in a scratch repository. They show the
order, the refusals and the resumption. They are not evidence that a closing
run passes at any head, and the runbook was not executed at one by this
lane; only its dry run was read at the wave-7 head. The runbook does not
archive a slot, observe the run a push starts, or publish.

Why the script is under `results/ci/`. For the reason `closing_record.py`
is: a receipt is about the tracked tree without `results/ci/` (D080), so the
file changes no content hash and no source digest. The commit that adds it
and the wave-8 entry changes `results/ci/` only and can be taken onto the
wave-7 head without reopening steps 1 to 3 there. The tests, the Makefile
targets, this entry and the repair of `dirty()` are source and belong to the
next head, where the order starts again at step 1 in any case.

Reversal clause: delete `results/ci/closure_runbook.py`, its tests and the
three Makefile targets; the hand runbook of `docs/RELEASE_ORDERING.md` is
unchanged and sufficient. Remove the `w8` entry of `closing_record.py` to
return to one open wave. Revert the `dirty()` commit separately if the
stripped reading is ever wanted back; `closure_runbook.py` does not depend
on it. If a closing run made with the runbook is found to have committed a
path outside its step's layer, the runbook is withdrawn by a dated entry and
that head is closed again by hand.

## D134 (wave-8 lane `wave6-closing-record-backfill`) — POST HOC, RETROSPECTIVE: wave 6 gets no closing record and no receipt; what history and the hosted run of its pushed head show is indexed under its own state, with the time it was read (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run and none rescored; no registered
point, interval, decision or status changes. No archived receipt or closing
record is changed, and `results/ci/closing_record.py` is not touched. No
count is stated here; every count, hash, time and run id is in
`results/ci/w6/README.md` and `results/ci/INDEX.json`, which
`results/ci/receipt_index.py` writes from git and from the stored
observation.

- **What was missing.** D120 and `docs/W6_INTEGRATION_REPORT.md` defer the
  outcome of the wave-6 closing run to `results/ci/W6_CLOSING.md`. That file
  was never written. D130 says so and rules that wave 6 "has no record and
  gets none". The wave-7 verifier lists it under open by design: wave 6 has
  no closing record. The index of `results/ci/` had no row for wave 6 at
  all, so a reader of `results/ci/README.md` could not tell a wave that was
  never closed from a wave that never existed.
- **What is not done, on purpose.** `results/ci/W6_CLOSING.md` is still not
  written, and no file is placed in the receipt slot of wave 6. A closing
  record written now would be a rendering made after the fact and would read
  as a timely one. D130's ruling and the rule of `results/ci/README.md` (a
  missing receipt is not added afterwards) both stand. The index now fails
  if that record, or any receipt outside `final_push/`, appears under wave 6
  later.
- **What is added.** `results/ci/receipt_index.py` gets a second list,
  `RETROSPECTIVE`, beside `ARCHIVE`, with wave 6 in it, and a fourth state,
  `not_closed_no_closing_run`. The state is assigned only to a wave of that
  list; the function that reads the receipts of a closing run cannot return
  it. For wave 6 the script recomputes, from git objects of the integrated
  head only: that no receipt about the head's contents and no record is in
  its tree; which top-level files of the slot were still the blobs of the
  wave-5 integrated head; and which files of the head name the absent
  record.
- **The hosted run, read late.** The push of the wave-6 head started a
  workflow run. `observe-final --wave w6` read it once through the GitHub
  REST API, by commit id, during wave 8, and stored the observation and the
  two receipts the hosted jobs uploaded, byte for byte, under
  `results/ci/w6/final_push/`. The run is of its own time; the reading is
  not. The observation file carries a `retrospective` field, both times are
  in it, and the rendering prints the distance between them. The run is not
  green, and the rendering says which step and which test; that agrees with
  blocking finding 1 of the wave-6 verifier, which read the same run when it
  was made. Nothing is rendered as a pass.
- **A sentence of D130 made exact.** D130 says "no receipt exists for the
  wave-6 head". No receipt was committed for it, and none is now a receipt
  of the wave. Two receipts did exist as artifacts of the hosted run; they
  are the files stored here. They are kept beside the state and no state is
  derived from them, the same rule as for the run on the pushed wave-5 head
  (D112). D130 is not edited.
- **Why a new state and not one of the three.** `not_closed_receipt_absent`
  says the receipts that exist are green and about the commit; wave 6 has
  none. `not_closed_receipt_not_green` says a receipt of the closing run is
  red; wave 6 made no closing run that was committed, and the red receipts
  are of the push run. Either label would say something the files do not.
- **Generated files that follow.** `results/ci/README.md`,
  `results/ci/INDEX.json`, and `results/ci/w6/README.md` are the rendering.
  `results/ci/SKIP_RECONCILIATION.{json,md}` (D127) read every receipt under
  `results/ci/<wave>/` and are regenerated for the two stored receipts; its
  check passes and reports no problem.
- **Tests.** `tests/test_receipt_archive.py` gains tests for the wave-6
  entry, for the slot comparison recomputed independently from git, for the
  two times of the observation, and for the refusal of a record or receipt
  added afterwards. Two existing tests are adapted, not loosened: the test
  that every archived file is the blob history has now iterates over the
  archived waves only and asserts they are exactly `ARCHIVE`; the test of
  the state names lists the fourth state and adds that the receipt rule
  never returns it.
- **What this does not show.** It does not close wave 6, and it does not
  show that the wave-6 tree validates: the one run recorded is red. It says
  nothing about the wave-7 head, whose receipts are the top-level slot;
  `make ci-receipt-check-all` and `make release-closure-check` answer that
  where they are run. No local fresh-clone run of the wave-6 head was made
  for this entry, and one made now would not be stored as its receipt. The
  hosted artifacts are read once; if the provider expires them the stored
  bytes cannot be fetched again, and the artifact digests in the observation
  are then the only link.
- **Not rebuilt in this lane.** This entry moves the decision range the
  paper prints. `paper/tables/provenance_macros.tex` and
  `results/provenance/tag_statement.json`, the PDFs, the arXiv manifest, the
  paper preflight and the release indexes are left to the integration and
  are stale on this branch until then. Only `tests/test_receipt_archive.py`
  and `tests/test_skip_reconciliation.py` were run; the full suite and
  `make validate` were not.

Reversal clause: remove `results/ci/w6/`, the `RETROSPECTIVE` list with the
state `not_closed_no_closing_run` and its rendering from
`results/ci/receipt_index.py`, the wave-6 tests and the two adaptations in
`tests/test_receipt_archive.py`, and regenerate `results/ci/README.md`,
`results/ci/INDEX.json` and `results/ci/SKIP_RECONCILIATION.{json,md}`. The
index then has no row for wave 6 again, as at the wave-7 head. No archived
record moves either way. The files under `results/ci/` do not enter a
receipt's content hash; the changes under `tests/`, `docs/` and the Makefile
do, as in any commit. If a later entry decides that a wave without a closing run should be
left out of the index altogether, this entry is withdrawn by that entry and
the stored observation is deleted with it, not edited.

## D135 (wave-8 lane `adversarial-integration-audit`) — POST HOC: the wave-7 integrated head read against its own claims; the lanes stand; "append-only" gets a gate; two sentences of the wave-7 report are corrected; the head is still not closed and this lane does not close it (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited or opened as a pull request. What was
rerun and what was not is in `docs/W8_ADVERSARIAL_AUDIT.md`; no count is
repeated here.

- **Why.** The wave-7 verifier's report is `needs-fix` with one blocking
  item: the head `89d2064e` is not closed under D107. This lane was asked to
  read the same head for weak lanes and unbacked claims and to make the
  smallest corrections. It was not allowed to run the suite, a fresh-clone
  receipt or a release rebuild, so it cannot close the head and does not say
  it did.
- **What the reading found about the lanes.** Nothing that withdraws one.
  The eight accepted lane heads and the merged wave-6 overlay branch are in
  the history; the two rejected heads are not. The generated files of the
  three lanes whose `--check` is cheap (D124, D125, D126) are current, and a
  digit changed by hand in a generated summary, a generated JSON file or a
  generated macro file fails the lane's `--check` in each case tried. D126's
  headline was read against the fields of its artifact it names and agrees
  with them. D128 remains what its entry says: tooling tested against stubs,
  no cell advanced. The three heavy rebuild checks (D121, D122, D123) were
  not rerun here; the verifier reran them.
- **Gap 1: "append-only" was a statement, not a check.**
  `docs/DECISIONS.md` opens with "append-only" and each integration report
  says `git diff --numstat` shows no deleted line. A person read that each
  wave. The frozen gate (D111) does not list the decision log, so an edited
  earlier entry failed no command. The property does hold at this head
  against every listed base; it was not enforced. Deleting a row of
  `results/v22/missing_cells/run_journal.jsonl` made `plan --check` report
  the plan stale, and rerunning `plan` would then accept the shorter
  journal. `results/provenance/frozen_bases.json` says its entries are
  "appended, never rewritten" and only `advance` kept to that.
- **What is added.** `scripts/append_only_gate.py` and
  `tests/test_append_only_gate.py`. For the three files it requires that the
  working-tree file begins with the file at every base of
  `results/provenance/frozen_bases.json` that carries it (the list of bases
  is compared as a list), and that the same is true at every commit
  descending from the previous integrated head, so a change that was later
  restored is seen. A base missing from the clone is a failure. In the part
  of the decision log after the previous integrated head, each heading is
  numbered on without a gap, ends with its date and states a reversal; an
  entry dated before the latest date above it is printed as a note and does
  not fail, because lanes are merged in merge order (D067) and not by date.
  `make append-only-gate` runs it
  and `make frozen-gate` now runs it after the frozen comparison, so it is
  part of the `frozen_gate` step of a receipt without a change to
  `scripts/ci_validate.py`. The test of the committed tree that needs no
  history runs everywhere; the comparison with history is the gate step, as
  for the frozen gate, and no skip site is added.
- **What the gate found on its first run, and what was done.** (1) Read
  over every commit after the wave-6 head it reported rewrites, all on
  commits of the wave-6 overlay branch, which forked before that head and
  was merged in wave 7. Those commits never held the wave-6 head's files, so
  that was a defect of the first draft of the gate and not a rewrite; the
  gate reads the commits that descend from the previous head and a test
  holds the case. (2) D125 is dated 2026-12-01 under D124, dated 2026-12-02.
  The commit that first carries D125's text (`f33fed633`) has an author date
  of 2026-12-02. The heading is not edited: it is below no listed base yet,
  but the rule here is that an entry is corrected by a later one. The gate
  prints it as a note; the date to read for D125 is 2026-12-02. The wave-7 verifier listed this as not
  blocking.
- **Gap 2: two sentences of `docs/W7_INTEGRATION_REPORT.md`.** Its preamble
  says of `results/ci/W7_CLOSING.md` and `results/ci/RELEASE_CLOSURE.md`
  that "if either file is absent at the head you read, that layer was not
  closed". `RELEASE_CLOSURE.md` is present at `89d2064e` and reads `closed`:
  it is the wave-5 record, about another tree, and
  `make release-closure-check` exits non-zero on it. Presence of that file
  shows nothing; the check is the test. Its §4 row 2 says the D107 order was
  "walked at the wave-7 head"; steps 1 to 3 were, steps 4 and 5 were not
  (`make release-order` prints `OPEN` with the CI layer not holding). Both
  sentences are withdrawn here, and a section stating this is appended to
  the report; no existing line of it is changed. D130 defers to the same two
  files in the same way and is read with this correction.
- **Not done, and why.** The blocking item is not closed. It needs a
  full-tier fresh-clone receipt, the hosted receipts and the closure record,
  in that order, at the head that carries every wave-8 source commit; this
  commit is itself a source commit, so the order starts again after it. The
  PDFs, the arXiv manifest, the release indexes, the preflight and the
  cross-gzip receipt are not rebuilt in this lane. Only the decision-range
  macro and the tag statement are regenerated
  (`scripts/provenance_consistency.py build`), so `make arxiv-check` and
  `make paper-preflight-check` are stale until the integration rebuilds
  them. If the integration renumbers this entry, the lane name in the
  heading identifies it and the Makefile help text, the gate's docstring, the
  report's appended section and `docs/W8_ADVERSARIAL_AUDIT.md` follow the
  new number.

Reversal clause: delete `scripts/append_only_gate.py`,
`tests/test_append_only_gate.py`, the `append-only-gate` target and the
second line of the `frozen-gate` target; the frozen gate is then what D111
left. If the gate fails on an honest history (a rebase of a lane onto a
later head is the likely case), fix the gate by a dated entry and do not
edit the record to satisfy it. If a file should stop being append-only,
remove it from `RECORDS` by a dated entry that says what replaces the
property.

## D136 (wave-8 lane `revenue-field-owner-decision`) — POST HOC: the contract and the registered runner name different revenue fields; the choice between them is put to the owner as one generated package with the affected rows, four options and a migration draft that is measured on scratch copies and not applied; nothing is decided and no frozen file is edited (2026-12-02)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. The number is the lane's; the integration may renumber it
(`DECISION` in `scripts/revenue_field_owner_decision.py` is the one place
the generated files take it from).

**What was open.** D124 and D125 measured that `CONTRACTS.md` names the fine
base `receita_bruta_periodo`, that `malha eval` and `malha rollout` read
that field from `truth/company.json`, and that the registered runner prices
on `world.json` `truth_fields.receita_bruta`. Both entries declared it and
did not fix it, because the contract, `src/` and the registered rows are
frozen. The wave-7 verifier lists it as not blocking item 5: declared, not
fixed. Nobody had written down what fixing it would consist of, what each
way of fixing it would move, or who decides.

**What was done.** `scripts/revenue_field_owner_decision.py` writes
`migration/revenue_field_draft/DECISION_PACKAGE.json` and its rendering,
`docs/REVENUE_FIELD_OWNER_DECISION.md`. Figures are generated and are not
repeated here.

- Affected rows. The worlds, defects, rows, cells and registered readings
  are read from the two committed reports of D124 and D125; nothing about
  the registered worlds is measured again. Each row whose loss differs
  between the fields is located in the committed row file by line, with the
  hash of the line. The rows that store a revenue other than the
  `truth/company.json` one are counted per world. Rows of the same files
  that belong to neither registered design are counted by pool and kept out
  of every other count.
- Options. K: keep and declare (the tree as it is). B: one module reads the
  revenue for every entry point, each takes `--revenue-field`, every default
  stays as it is. W: as B, and every default is the `world.json` field. C:
  as B, and every default is the `truth/company.json` field. No option
  reprices a committed row.
- Migration draft, under `migration/revenue_field_draft/`. One mechanism
  patch for `src/malha/cli.py` and `scripts/run_v2_ablation.py` that adds
  `src/malha/eval/revenue.py`; two one-line patches that set the defaults
  for W and for C; three draft paragraphs for `CONTRACTS.md`, one per
  option; and a gate test that prices one injected world through every entry
  point on each field, which is the gate D124 asks a later registration for.
  A row records the name of its field only when the field is not the
  historical one of the entry point that wrote it, so a row without the key
  keeps its meaning and the historical row shape is kept byte for byte.
- Measurement of the draft. Each option's patches are applied to a scratch
  copy of `src/`, the runner and the contract. The world the D124 report
  names is emitted once by the frozen generator, held to its hash in the
  committed pool manifest, and priced there through `malha eval` and through
  the runner's own scripted-arm function, by default and on each field. The
  gate test is run on each copy. The package records, per option, whether
  the default output of each entry point is byte-identical to the frozen
  source's, whether the entry points agree by default, and which arms no
  longer give the committed loss by default.
- What adoption would have to rebuild. The committed files that hold the
  current hash of a file the draft edits are listed, found by content hash.

**What it found.** In `docs/REVENUE_FIELD_OWNER_DECISION.md`, sections 2, 4
and 5. In words: the mechanism alone changes no default output of either
entry point and leaves the two defaults different, so it names the
difference and does not remove it. W and C each make the entry points agree
by default, from opposite sides: under W the default of every entry point
gives the committed loss and `malha eval` changes; under C `malha eval` is
unchanged and the runner's default stops giving the committed loss in the
arms the D124 report lists as moving. Under every source option the
committed rows are reproduced by default or by the flag.

**The resolution.**

1. *The choice is the owner's and is not made here.* The package is the
   input to it. `migration/revenue_field_draft/OWNER_DECISION.json` is
   written by a person; the script prints a template and never writes the
   file. Until it exists the tree is option K.
2. *No draft patch is applied.* `make revenue-field-owner-check` fails if
   `src/malha/eval/revenue.py` exists without an owner decision on file, or
   if the decision names a package other than the committed one. Applying a
   source option edits frozen files and needs the owner's own dated entry
   that authorises it; this entry does not.
3. *The lane's recommendation is recorded as a recommendation.* K now; W at
   the next edit of `src/` that the owner authorises for another reason. The
   reasons and the case against are in section 6 of the document. Which
   field the statute means is not said.

**What it does not show.** Which field the statute means. Anything about a
pool other than the two registered designs, or a loss profile other than
`neutral`. The effect of an option on a world other than the one priced:
the row counts carried into the options table are the D124 report's, and no
pool was rerun under a patched source. That the patches are final: they are
a draft, linted and measured on a copy, and the full suite was not run on a
patched copy, so the tests an adoption would have to re-pin are not listed.
The other readers of either field under `scripts/` are listed and not
routed. The list of pinning files is found by content hash; the frozen gate
compares against commits and is not in it.

**What is added.** `scripts/revenue_field_owner_decision.py`,
`migration/revenue_field_draft/` (the patches, the draft gate test, the
generated package), `docs/REVENUE_FIELD_OWNER_DECISION.md` (generated),
`tests/test_revenue_field_owner_decision.py`, `make revenue-field-owner` and
`make revenue-field-owner-check`, one paragraph in `docs/COVERAGE.md` and
one in `docs/REPRODUCTION.md`. The tests type no figure. The decision-range
macro of the paper is not regenerated in this lane; as in waves 5 to 7 that
is left to the integrated head, and until then `make provenance-gate` and
the decision-range test report the new entry.

**Reversal.** Delete the script, the test, `migration/revenue_field_draft/`,
the generated document, the two Makefile targets and the two prose
additions. No other file depends on them and no registered number moves
either way. If a row that moves is shown to be missing from section 2, or
an entry point that prices a world to be missing from the draft, the
affected part is withdrawn and rebuilt. If the owner writes a decision, it
is a new dated entry and this one is not edited.

## D137 (wave-8 lane `fp-blind-review-completion`) — POST HOC: the second machine dry run of the false-positive review, rejected in wave 7 as a failing record with no gate, is completed: its two failures are explained and fixed, each check gets a control that shows it can fail, and a test and three targets read the record; no packet with real scan images; still no human verdict (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. No file of `fp_protocol.INSTRUMENT_FILES` and no issued file is edited,
so the D116 pin and protocol hash are the ones committed. No episode was run
or rescored and no reported number changes. Numbers are not repeated here;
`results/v22/fp_audit/machine_dry_run/MACHINE_DRY_RUN.json` and `.md` hold
them.

- **What was rejected.** The wave-7 lane `fp-blind-review-dryrun` (`078fc37e`)
  left `scripts/fp_machine_dry_run.py` and a record that said FAIL, with no
  test, no target and no entry; its script named D121, which is another
  entry. D130 rejected it. This entry takes the script and not the record.
- **Failure 1, trail alteration T06 not caught: a defect of the alteration.**
  The helper that recomputes the chain put the right starting hash back into
  the first entry, so the "altered" trail was the original. The helper now
  takes the starting hash it is to use. Every alteration is recorded with
  whether it changes the trail at all, and one that does not fails the run.
  Each is verified three ways: with the file only, with the starting hash
  (protocol hash, issued pin, label), and with the entry count and head hash
  kept elsewhere. T06 is caught only by a verifier that is given the starting
  hash; a cut tail and a whole rewrite are caught only with the anchor. The
  record says so and `trail-verify` now takes the starting hash from the
  committed protocol and pin unless told not to.
- **Failure 2, the coordinator's steps opened the key and the population:
  confirmed as the pin check, and only in the closure.** The trace now has
  one phase per group of steps and keeps, for a forbidden file, the calling
  functions under `scripts/`. The opens are in the closure and nowhere
  earlier, and all come from `fp_protocol.issued_now`, which D116 says hashes
  the key and the population as bytes. The rule is written down: before the
  estimate no step opens the key, the population, the episode rows, the
  estimate, a blinding report or a truth file, except that function, counted
  apart, and never in a rater's steps. The wave-7 text assumed the estimator
  reads `key.csv`; it does not, it derives the key from the episode rows, so
  the positive control is now those files and they are on the forbidden list.
- **Controls added, each recorded.** (a) Four opens made on purpose: three
  must be flagged, the pin check must be let through. (b) Each two-rater
  pattern's expectations applied to every other pattern's outcome must be
  rejected. (c) The packet check is put to both role packets written over
  stand-in image bytes and damaged nine ways; each damage must be named under
  its own field. (d) Apart from the hand-audit block, the estimator's output
  in every pattern must equal the committed `fp_audit.json`. (e) Every
  pattern's sheets must be refused by the intake checker when their directory
  is taken to be the repository's, and every judged row and attestation must
  carry the dry-run label.
- **Reading the record.** `fp_machine_dry_run.py verify` (seconds) recomputes
  the verdict from what the record lists rather than trusting its `ok`, checks
  the trail against the committed protocol, pin and recorded head, and fails
  on a code, an item id or an evidence file name in the directory.
  `tests/test_v22_fp_machine_dry_run.py` runs the dry run once and compares
  the committed files byte for byte, edits the record thirteen ways that must
  each be refused, and pins the source of `issued_now`. Targets:
  `fp-machine-dry-run`, `fp-machine-dry-run-check`,
  `fp-machine-dry-run-verify`, `fp-packet-receipt`.
- **Run time.** The estimator's two steps that take no verdict are computed
  once per distinct argument list inside the run and reused; the step that
  reads the sheets runs every time. The estimator's file is not edited and
  the functions are put back; the record counts calls and computations.
- **What this is not.** No verdict and no guess was entered by a person, and
  none is committed from a program. Every code is a function of an item id
  (for two patterns, of nothing), produced in a temporary directory under
  ids the intake checker reserves for rehearsals. `verdicts/`,
  `reconciliation/` and `blinding/` hold no reviewer file, `fp_audit.json`
  says `not_done` and `fp_protocol.py verify` says `not_started`. The record
  is evidence of nothing about a claim, an arm, or the instrument in a
  person's hands. The trail is not a step of the protocol.
- **Not done.** No world was regenerated: the pinned Tesseract is not
  installed on the shared machine and the first rater's packet needs the
  worlds of the whole primary sheet. `PACKET_RECEIPT.json` is therefore
  absent, `verify` prints that and does not fail on it, and the D116 item "no
  role packet with real scan images" is still open. The changed-scan-image
  damage is not run on stand-in images. `scripts/rebuild_v22.sh` does not run
  this script, so `results/v22/WRITERS.json` is untouched.
- **Limits.** The trace covers Python `open` in one process for one pattern;
  a file read when a module is imported, before the first step, is not seen,
  nor is a child process or a person. It shows which function took the bytes
  of the key, not what the function did with them; the test pins that
  function's text instead. The cross-pattern control shows the expectations
  differ between patterns, not that they are the right expectations. An
  unresolved disagreement does not stop a closure (the closure records how
  many were left); that is observed and left to the owner.

Reversal clause: delete `scripts/fp_machine_dry_run.py`,
`results/v22/fp_audit/machine_dry_run/`,
`tests/test_v22_fp_machine_dry_run.py`, the four Makefile targets and
`docs/W8_FP_MACHINE_DRY_RUN_REPORT.md`. D116 is then as it was. If the record is ever
found to pass with one of its controls failing, the record is withdrawn by a
dated entry and not edited. If an instrument file changes, the protocol hash
moves and `verify` fails until the run is repeated; that is the intended
behaviour and not a reason to loosen the check.

## D138 (wave-8 lane `frontier-quota-controller-hardening`) — POST HOC: no open cell advanced and no provider request sent; the guard now refuses a real run inside a window the provider said is closed, keeps one episode per usage window, and the tree gains a resume manifest, a journal/row reconciliation and stub negative controls (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`. No sealed
result input is edited and no file under `results/v22/glm_agent_shards`,
`results/v22/frontier_shards`, `results/v22/vlm_ocr_shards` or
`results/v22/missing_cells/measured` is written. No episode row, transcript,
usage row or journal row was added, so no count, score, contrast, registered
reading, table, macro value other than the decision range, or sentence of the
paper or the README changes. Numbers are not repeated here; they are in the
generated files named below. Every addition is outside the frozen paths:
`scripts/v22_missing_cells.py`, `scripts/v22_missing_cells_cloud.sh`, the new
`scripts/v22_missing_cells_controller.py`, `tests/test_v22_missing_cells_controller.py`,
two `Makefile` targets, and generated files under `results/v22/missing_cells/`
and `docs/`.

- **No request was sent, on purpose.** The credential was present in the
  environment of this lane (never printed or written). The last committed
  statement (D128) says the weekly window is closed for days, and the point
  of this entry is that the controller does not ask inside such a window.
  The one real invocation of `scripts/v22_missing_cells.py run` made here, on
  an open frontier cell with a token cap, was refused by the committed
  statement with exit 75 before any request, launch or journal row. The
  journal is byte-identical to the wave-7 head. No cell was advanced:
  `agent_v2_ledger+deepseek` and `agent_v2_sql+deepseek` stand where D105
  left them, the legacy-pool hybrid cell stays blocked, and
  `docs/V22_MISSING_CELLS_FRONTIER.md` still draws no reading.
- **Window episodes, from the committed 429 statements.** `window_state` now
  groups the statements of each usage window into episodes: statements whose
  reset intervals overlap are one episode, whose interval is their
  intersection; a statement made after that interval starts a new episode; a
  statement that does not overlap inside it is counted as conflicting and
  widens the episode. The committed statements and what they form are in
  `provider_window_state.episodes` of `results/v22/missing_cells/PLAN.json`
  and in the section "Do the statements agree with each other" of
  `docs/V22_MISSING_CELLS.md`. Agreement shows that the provider counted down
  to one instant while it was asked; it does not show that the instant will
  hold, because the allowance can be changed on the account.
- **The statement that binds.** Before this entry the last statement alone
  decided, so a later statement about a shorter window would have replaced an
  earlier one about a longer window that was still closed. The binding
  statement is now the live episode with the latest reset (`binding`); an
  episode is live until a request succeeds after its last statement.
  `window_verdict`, `window --wait-max-min` and `resume_schedule` read it. On
  the committed files the binding interval equals the D128 interval, so
  `resume_schedule.not_before` does not move.
- **`run` reads the statement first.** A real `run` whose chosen cells are
  open exits 75 while the binding statement says a window is closed: no
  request, no launch, no `start` row, and before the credential and pool
  checks. `--ignore-window-statement` asks anyway and the `start` row records
  that and the verdict. An answered `window --probe` supersedes the statement
  as before. `run --dry-run` prints the same verdict on a `WINDOW` line and
  sends nothing. D128's behaviour is restored by passing the flag.
- **Resume manifest.** `results/v22/missing_cells/RESUME_MANIFEST.json`
  (`scripts/v22_missing_cells_controller.py manifest`): digest and length of
  the journal, per shard the digest of the sealed lane file and of the post
  hoc file, the digest of every successful post hoc row, the pending units
  and the runner arguments, and the binding statement. It reads no clock.
  `manifest --against-rev REV` compares an earlier manifest with the tree and
  exits 1 when the journal or a usage file no longer starts with the bytes it
  had, a successful row is gone or altered, a sealed lane file differs, or a
  finished unit is pending again. The wrapper runs it against `HEAD` after
  its recount step.
- **Every post hoc row against the journal.**
  `results/v22/missing_cells/MEASUREMENT_AUDIT.json` (`audit`): per shard and
  per usage file, the rows, the successful rows and the tokens in the file
  against what the journalled launches recorded; every timestamped row inside
  a journalled run that names its cell; successful rows carry tokens; no unit
  succeeds twice; the lane prefix intact; per run, the spend column is the
  running sum and every run has an `end` row. The audit holds on the
  committed files; the counts are in the file. Its limit, stated in the file:
  it compares two committed files with each other, so it shows that no row
  was added, removed or re-tokened outside a journalled launch, not that the
  provider produced the row. A row and a journal line forged together pass.
- **Negative controls.** `results/v22/missing_cells/NEGATIVE_CONTROLS.json`
  (`controls`): the guard, the audit and the manifest check run in temporary
  trees against a stub launcher and a stub probe. Each control states what
  must be refused and what was observed (exit, launches, probes, journal
  rows written, files changed); two positive controls show the same stubs
  pass when nothing is wrong. The controls and their outcomes are in the
  file and in `docs/V22_MISSING_CELLS_CONTROLLER.md`. They are observations
  of stubs with made-up times: they say what the code does, not what the
  provider does, and none of them is a measurement.
- **Not exercised against the provider.** The refusal has met the real
  committed statement once (above) and stubs otherwise. No real reset, no
  real answered probe after a closed window and no real resume happened in
  this lane, so the path from a reopened window to new rows is still covered
  by stub tests only. D128's overload recheck and bounded wait are in the
  same state as D128 left them.
- **Validation of this lane, stated as it is.** Run one file at a time:
  `tests/test_v22_missing_cells_controller.py`,
  `tests/test_v22_missing_cells_quota.py`, `tests/test_v22_missing_cells.py`,
  `tests/test_v22_missing_cells_e2e.py`,
  `tests/test_v22_missing_cells_measured.py`,
  `tests/test_v22_missing_cells_backtest.py`; `ruff` on the changed files;
  `plan --check`, `journal --check` and
  `scripts/v22_missing_cells_controller.py all --check`. The full test suite,
  `make validate` and the CI tiers were not run: the machine is shared and
  the lane's instructions leave broad validation to the integration. Step 6b
  of the wrapper was run by hand at the repository root, not through the
  wrapper's end-to-end test, whose tree does not hold the controller script
  (the wrapper skips the step there and says so). The wave-7 verifier's
  blocking finding (the head is not closed under D107) is outside this lane
  and is not touched by it.
- **Left for the integration.** `PLAN.json`, `docs/V22_MISSING_CELLS.md`,
  this file and four new generated files changed, so the release indexes,
  the paper preflight, the cross-gzip receipt and the CI receipts must be
  rebuilt in the order of D107. `scripts/ci_validate.py` was not given a
  step for `make missing-cells-controller-check`, because its step list is
  named by the CI receipts; the integration decides. This entry moves the
  decision-range macro (D073); the macro was regenerated here, the PDFs and
  the arXiv manifest were not. Sibling lanes of this wave may also have
  numbered an entry D138; the integration renumbers, and the number is also
  the constant `DECISION` of the controller script and appears in
  `scripts/v22_missing_cells.py`.
- **Still open.** Everything D105, D118 and D128 listed. The same wrapper
  command resumes after the reset.

Reversal clause: revert `scripts/v22_missing_cells.py` and
`scripts/v22_missing_cells_cloud.sh` to their D128 state, delete
`scripts/v22_missing_cells_controller.py`,
`tests/test_v22_missing_cells_controller.py`, the two `Makefile` targets,
`docs/V22_MISSING_CELLS_CONTROLLER.md` and the three files
`RESUME_MANIFEST.json`, `MEASUREMENT_AUDIT.json` and `NEGATIVE_CONTROLS.json`
under `results/v22/missing_cells/`, and rerun
`scripts/v22_missing_cells.py plan`; the ledger then reads as D128 left it.
`--ignore-window-statement` alone restores the D128 behaviour of `run`
without reverting anything. If a later probe shows that a window reopened
before the interval its statements gave, the refusal inside a stated window
becomes opt-in by a dated entry and the default returns to asking.

## D139 (wave-8 lane `preregv3-owner-execution-pack`) — POST HOC: the owner's push of the recorded `prereg-v3` tag gets an execution pack: the object checked by hand, the exact command, a guard that refuses anything else, the state of the records, and a rollback; the remote was read again and has no such tag; nothing is pushed and nothing is decided (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed on any repository other than scratch directories on disk,
no history was rewritten, no date was set by hand, no owner decision was
written.** Hashes, counts and times are in the generated files named below,
not here. The wave-7 verifier's blocking finding (the head not closed under
D107) is not this lane's and is not touched by it.

- **What D117 left.** D117 made the decision one page with a preflight and a
  postflight. Five things about carrying it out were still prose or absent:
  comparing a repository with the recorded object needed git and a rebuild;
  the owner's command had a placeholder for the remote and had only been run
  inside a test of the package; nothing said which records of the tree change
  after a push and which had; "can it be undone" was one sentence; and
  nothing but that sentence stood between a tag made today and the remote.
- **The object, by hand.** `scripts/prereg_v3_execution_pack.py verify-object`
  recomputes the recorded tag object from the bytes in the D103 closure with
  the standard library: the tag hashes to the recorded identifier, names the
  recorded commit under the registered name, the commit has the recorded tree
  and one parent that is a root, neither carries a signature, and every
  object of the closure hashes to its identifier. The pack carries the
  SHA-256 of the tag's bytes and four one-line commands with what each
  prints, so the comparison can be made in any repository without this
  tree's code; `--repo` runs it.
- **The command.** The pack writes the owner's command in full: the remote is
  the one the committed tag audit names, there is one refspec with the
  registered name on both sides, and no option that sends another ref or
  overwrites one. A rehearsal with `--dry-run` comes first. `lint-command`
  refuses any other shape, and `check` runs it over the pack's own command.
  `stage` runs the D117 preflight, rebuilds the tag into an empty directory,
  installs the guard there and writes the remote's refs beside it; it prints
  the commands only on go.
- **The guard.** A `pre-push` hook, installed in the staged repository by
  `stage` and in a working clone by `install-guard`. It does not judge a push
  that does not name the registered tag. One that does is refused unless the
  object is the recorded one, it goes alone, the remote has no tag of that
  name, and a valid owner decision to push is on file. A deletion of the name
  is refused unless a variable holds the recorded identifier. `check` also
  reads every program under `Makefile`, `scripts/`, `.github/` and `src/` for
  a call that pushes, makes a tag or writes a ref; one site is found, the
  D103 rebuild into a directory it has just made, and it is declared.
- **Where the records stand.** The pack derives one migration state from the
  committed files and lists the steps in order with who does each and which
  one writes to the remote (one does, and it is the owner's). The state in
  force is `not_started`. A record that has the tag on the remote without a
  valid decision, or a tag of that name that is another object, is
  `inconsistent` and fails the gate.
- **Rollback.** For each state the pack says what is undone and how; after a
  push it is the deletion of the one name by the owner and `verify-rollback`,
  which reads the remote and fails if the name is still there or any other
  ref of the snapshot was deleted or rewritten. The pack lists what a
  rollback does not undo: copies made meanwhile, the objects served by
  identifier, the hosting service's log, the committed decision. History is
  not rewritten in either direction.
- **Rehearsed on disk only.** `tests/test_prereg_v3_execution_pack.py` runs
  the sequence against a scratch bare repository with a decision marked as a
  test fixture and kept outside the tree: the hook refuses the recorded
  object without a decision, a tag made today under the name, and the
  recorded object sent with a second ref; the rehearsal sends nothing; the
  command prints the line the pack says and the remote lists the two lines
  the pack says; the deletion is refused without the variable and, with it,
  leaves the other ref where it was.
- **The remote was read again.** `stage` and `postflight` were run once
  against the public remote from this lane's head and rewrote
  `results/provenance/prereg_v3_owner_preflight.json` and
  `results/provenance/prereg_v3_owner_postflight.json`: every preflight check
  passes except the owner decision, so the verdict is no-go; the tag is not
  on the remote, the earlier registration tags are where the audit saw them,
  and no ref of the snapshot changed between the two readings. The D117
  package was rebuilt for the new observations.
- **Limits.** A hook is a local file: `--no-verify`, another clone or another
  machine is not stopped by it, and it cannot tell who wrote the decision
  file. A tag that reached the remote some other way is seen by the
  postflight and the tag audit afterwards, not prevented. The scan reads call
  sites by name and shape, not what a program does at run time, and it does
  not read `tests/`. The migration state reads committed files, not the
  remote. The observations are one machine's reading on one day. **None of
  this dates the registration:** a push would add the day the remote
  receives the tag, which is after the measurements, and the evidence level
  is the same before a push, after it and after a rollback. Two skip sites
  of the new test are declared for the D127 gate and its rendering was
  rebuilt. The decision-range macro and the tag statement (D073) were
  regenerated for this entry; the PDFs, the arXiv manifest and the release
  indexes were not rebuilt on this lane.

Reversal clause: to withdraw the pack, delete
`scripts/prereg_v3_execution_pack.py`, its test,
`results/provenance/prereg_v3_execution_pack.json`,
`docs/PREREG_V3_EXECUTION_PACK.md`, the `Makefile` lines, the two rows in
`scripts/skip_reconciliation.py`, and the paragraphs that name this entry in
`docs/PREREG_V3_TAG_RUNBOOK.md` and `docs/PROVENANCE.md`; D117 and its
package are untouched by that, and the two observation files may stay as the
later reading they are. Keep this entry in every case. If the owner pushes,
declines or rolls back, that is reported in a new entry; this one is not
edited to say it.

## D140 (wave-8 lane `hf-upload-operator-runbook`) — POST HOC: the four committed records of the Hugging Face folder are read together; the offline proof's package section is found to be about an older builder than the index's; each planned command is checked against the plan's target and given its credential scope; one go / no-go command that asks for no credential (2026-12-02)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No episode was run or rescored
and no registered point, interval, decision or status changes. No number is
repeated here; every count, digest and commit is printed by the commands
named below from the committed files. Nothing was tagged, deposited,
submitted or opened as a pull request, and **nothing was uploaded**: this
machine holds no Hugging Face credential, and the script added here has no
upload code.

Context. The index (D079), the upload plan with the remote listing (D095,
D129), the cross-gzip receipt (D089) and the offline proof (D114, D129) are
written by four commands and each has a check of its own. No check read
another record. `make hf-offline-proof-check` compares the hashes of the
builder scripts with the tree and does not ask from which commit the package
section was measured; the offline proof is not a layer of D107, so
`make release-order` does not read it. The wave-7 verifier ran both checks
and both exit 0.

- **Addition.** `scripts/hf_readiness.py`, `tests/test_hf_readiness.py`,
  `docs/HF_UPLOAD_RUNBOOK.md` and four Makefile targets: `hf-readiness`,
  `hf-readiness-attacks`, `hf-commands`, `hf-upload-gate`. No existing
  script, test, receipt, index or generated note is edited, so the hashes
  the D089 and D114 receipts name are unchanged and neither receipt is
  made stale by this entry.
- **What `make hf-readiness` found at this head.** Every row that compares
  the index, the plan, the listing and the cross-gzip receipt holds, among
  them two that no check made before: the archives of the release call in
  the cross-gzip receipt are, byte count and digest, the archives the
  manifest lists, and `UPLOAD_PLAN.md` is what `UPLOAD_PLAN.json` renders
  to. One row does not hold: the package section of
  `results/release/hf_offline_proof.json` was measured from an earlier
  commit than the index names, and `scripts/build_hf_artifacts.py` changed
  between the two (the edit of D129). So the sentences of
  `docs/HF_OFFLINE_PROOF.md` section 1 (two builds identical, the audit
  passes, the folder equals the committed index) are about the builder
  before D129 and the index before the wave-7 one. The receipt says which
  commit it measured; nothing compared that with the index. The row is
  `stale` and names `make hf-offline-proof`. It was not run in this lane
  (two builds in two clones; the lane was limited to focused checks). The
  stale-state rows of the receipt (section 2) use a fixture repository and
  are repeated by `make hf-offline-proof-check`; they are not affected.
- **`lagging`.** The offline-proof receipt is a source path, so it is in
  the tree of the commit the index names and can never have been measured
  from it. The reading accepts an earlier commit as `lagging` only when it
  is an ancestor of the index's commit and the two builder scripts are the
  same blobs at both; the gate then requires the independent audit on the
  folder built from the index's commit on the operator's machine. A
  builder that changed in between is `stale`; a commit outside the history
  `fails`; a commit the clone lacks is `not_checked` and counts as stale.
- **Planned commands.** Each command of the committed plan is parsed
  against a grammar (the pinned CLI; the account check first, the round
  trip last; tags and one upload on the plan's repository and type; the
  old-state tag pinned to the observed head; no option that deletes,
  redirects, opens a pull request or carries a token; no other hub command
  or shell). `make hf-commands` prints each with what it writes and
  whether it needs a token that can write to the plan's repository, any
  valid token, or none. It runs none of them.
- **Stale-release attacks.** `make hf-readiness-attacks` applies each
  mutation of its list to a copy of the committed files in memory and
  requires the named row to take the named status; the test suite does the
  same and requires every row that holds to be moved by at least one
  attack. The list and its outcome are printed by the command.
- **No upload without an existing credential.** `make hf-upload-gate` is
  ready only if the reading is consistent, `make release-closure-check`
  passes, the committed plan observed the remote and has no blocker, and
  the built folder passes the audit, equals the index and was built from
  the index's commit. It then exits 0 with a credential already present
  and 3 without, the exit code of `make hf-publish` for the same reason.
  It never asks for a credential, logs in or reads a token's value, and a
  credential never turns `not ready` into `ready` (tested). At this head
  it says `not ready`.

Not shown, and what remains. No command of the plan has been accepted by
the real hub. The grammar is written from today's plan and shows scope, not
acceptance. Whether a token has the scope a step needs is known to the hub
only. The attacks mutate committed files and rebuild nothing; a state the
list does not name is not covered. The head of this lane is not closed
under D107 (the wave-7 verifier's blocking item is another lane's), no CI
receipt is about it, and only the focused test file of this lane was run.
For the integration: run `make hf-offline-proof` once, before the source
commit of the closing order, so the package section is about the present
builder; `make hf-readiness` then reads `lagging` after the index is
rebuilt and exits 0. The decision range and tag statement were
regenerated for this entry (D073); the PDFs, the arXiv manifest and the
paper preflight were not rebuilt in this lane, so the tests that compare
them with the source fail here until the integration rebuilds them once.

Reversal clause: delete `scripts/hf_readiness.py`,
`tests/test_hf_readiness.py`, `docs/HF_UPLOAD_RUNBOOK.md` and the four
targets. Nothing else reads them; D079, D089, D095, D107, D113, D114 and
D129 are unaffected, and the four records are again checked one at a time.

## D141 — wave-8 integration: ten lanes merged, entries renumbered, wave 7 closed after the fact and archived, the open wave is wave 8 (2026-12-02)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, which now also runs the
append-only gate of D135). The integration ran no agent episode and rescored
none; no provider was called; no registered point, interval, decision or
status changes. Numbers are not repeated here. Nothing was tagged, uploaded,
deposited, submitted or opened as a pull request. What was validated on the
integrated tree, and what was not, is in `docs/W8_INTEGRATION_REPORT.md` and
in the files under `results/ci/`; the outcome of the wave-8 closing run is in
`results/ci/W8_CLOSING.md` and `results/ci/RELEASE_CLOSURE.md` if those files
are about this head, and nowhere if they are not. This entry does not say the
wave-8 head is closed.

- **What was merged.** As merge commits on `hillclimb/w8-integrated-malha`,
  each from the wave-7 head (`89d2064e`), in this order:
  `h5-depth-rebuild-integration`, `release-order-rejected-audit`,
  `d107-closure-automation`, `wave6-closing-record-backfill`,
  `adversarial-integration-audit`, `revenue-field-owner-decision`,
  `fp-blind-review-completion`, `frontier-quota-controller-hardening`,
  `preregv3-owner-execution-pack`, `hf-upload-operator-runbook`.
- **What was not merged.** No lane was rejected. No lane's copy of a layer
  file of D107, of the decision-range macro or of the tag statement was
  taken; those are rebuilt once here.
- **Renumbering.** Every lane appended an entry numbered D131. By the D067
  rule they are numbered in merge order: D131
  (`h5-depth-rebuild-integration`, merged first and unchanged, because its
  committed, hashed files carry the number), D132
  (`release-order-rejected-audit`), D133 (`d107-closure-automation`), D134
  (`wave6-closing-record-backfill`), D135 (`adversarial-integration-audit`),
  D136 (`revenue-field-owner-decision`), D137 (`fp-blind-review-completion`),
  D138 (`frontier-quota-controller-hardening`), D139
  (`preregv3-owner-execution-pack`), D140 (`hf-upload-operator-runbook`).
  Each of the nine was renumbered on a preparation commit before its merge,
  in the entry and in every file of the lane that states the number;
  generated files that state it were then rebuilt by the lane's own script
  on the merged tree. No entry merged before wave 8 was renumbered.
- **Wave-7 verifier, the blocking finding (head `89d2064e` not closed under
  D107; no receipt; `results/ci/W7_CLOSING.md` absent).** Step 4 and step 5
  of the order were run afterwards on a branch that descends from the pushed
  wave-7 head by commits under `results/ci/` only: the fresh-clone receipt
  of the full tier, the two hosted receipts fetched from the run the push of
  that head had started, the record, then the closure record. Those commits
  are merged here (`d413723d0` through `2421195d3`, then `7661d05bf` and
  `f0e2c3cb0` through `c01fe917a`). The record itself says it was written
  after the push and that the pushed head did not contain it; that sentence
  is computed (D132), not typed. `hillclimb/w7-integrated-malha` on the
  remote is not moved: it stays the commit `results/provenance/frozen_bases.json`
  lists for wave 7, because D111's gate reports a listed base that moves to
  another ancestor of HEAD as stale and `advance` appends only. So the
  wave-7 branch as pushed still does not contain its own record; the record,
  its receipts and the closure record about it are in the history of this
  branch and nowhere else. The sentence of `docs/W7_INTEGRATION_REPORT.md`
  that the verifier called an overclaim is not edited; D135 withdrew it and
  appended a section to that report.
- **Wave 7 archived.** By the rules of `results/ci/README.md` for a later
  wave: the five files of the slot are copied unchanged to `results/ci/w7/`,
  the wave is in `ARCHIVE` of `results/ci/receipt_index.py`, and its entry
  in `WAVES` of `results/ci/closing_record.py` is pinned to the commit the
  receipts were run on, which is the pushed wave-7 head. `--check --wave w7`
  re-renders `results/ci/W7_CLOSING.md` byte for byte. The sentences of D132
  about the pushed head were computed against HEAD while the wave was open;
  for the archived record they are computed against the pinned commit
  (`PUSHED_AT_ARCHIVE`), so the record no longer moves with HEAD. The
  index, the per-wave labels and the skip reconciliation were re-rendered.
- **The open wave is wave 8; its pushed-head entry is added after the push.**
  D133 opened wave 8 beside wave 7. D132's test requires every open wave to
  have an entry in `PUSHED_HEAD`, so that no open record falls back to a
  typed sentence, and the entry is a commit that has been pushed. The order
  of D107 pushes the head after step 3 without its record, because the
  hosted jobs run on pushed contents. The commit pushed there is then entered
  in `PUSHED_HEAD` by a commit under `results/ci/` only, before the record is
  rendered. Between the source commit and that commit `PUSHED_HEAD` is empty
  and
  `tests/test_closing_record_pushed_head.py::test_the_committed_script_types_no_author_and_imports_one_script`
  fails on it; the test is not changed for that. A hosted run started by a
  push made in that interval is therefore not green, and the hosted receipts
  are those of the run on the commit that carries the entry, which has the
  same contents outside `results/ci/`.
- **Tests adapted, none loosened.** Four tests assumed wave 7 open: two of
  `tests/test_closure_runbook.py` and the fixture and one test of
  `tests/test_closing_record_pushed_head.py`. The ones that exercise an open
  wave 7 open it again inside the test; the one that reads the committed
  script now asserts that wave 8 is the only open wave, that wave 7 is
  archived, and that an archived record carrying the sentences is pinned to
  a commit. Every assertion about what an archived wave may be is unchanged.
  `tests/test_prereg_v3_execution_pack.py` built a scratch committer address
  as one literal, which `make privacy-gate` reads as a mailbox; it is built
  from two strings, as the other tests do. The gate was not changed.
- **Frozen-base record advanced.** `scripts/frozen_base.py advance` appended
  the wave-7 head as pushed. The frozen paths are identical between the two
  heads.
- **Wave-7 verifier, non-blocking findings that a lane answered.** The
  contract and the runner naming different revenue fields: D136 puts the
  choice to the owner and applies neither. `scripts/posthoc_h5_depth.py`
  outside the governed rebuild: D131. The integration report being absent
  from the remote: `docs/W8_INTEGRATION_REPORT.md` is committed with this
  entry.
- **Left as the lane left it.** `scripts/ci_validate.py` has no step for
  `make missing-cells-controller-check` (D138): the receipts name its step
  list, and the archived receipts of wave 7 were written with the list as it
  is. The check is a make target and a test.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs, the arXiv manifest, the offline proof (D133 changed
  a script it hashes), then in the D107 order the release indexes, the paper
  preflight and the cross-gzip receipt; and every generated file of a merged
  lane that hashes a file another lane changed.
- **Not done.** The `prereg-v3` tag is not pushed (D139 prepares the owner's
  push and runs none). Nothing is on Hugging Face (D140 uploads nothing). No
  human false-positive verdict exists and the packet receipt with real scan
  images is not written (D137). No open frontier cell was advanced (D138).
  The revenue-field choice is not made (D136). Wave 6 has no record and
  gets none (D134). `make writers-audit` was not rerun by the integration:
  no lane other than D131's changed `scripts/rebuild_v22.sh`.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. To withdraw the archiving of wave 7, revert the
commit that adds `results/ci/w7/` (the open entries are then waves 7 and 8
again, and the runbook of D133 refuses wave 8 until wave 7 is archived). To
withdraw the wave-7 closing run itself, revert the merges `2421195d3` and
`c01fe917a`; `results/ci/W7_CLOSING.md` is then removed and wave 7 is, as
before, a head pushed without a record. Reverting the commit that advances
`results/provenance/frozen_bases.json` makes the gate report the record
stale again.

## D142 — wave-8 closing order: one test waits out the journal's one-second resolution; the closing record names a record outside the repository by its path (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. This entry
adds two things D141 does not list, both found while walking the D107 order
at the wave-8 head, and it does not say that head is closed: the outcome is
what `make release-closure-check` and `make closure-verify CLOSURE_WAVE=w8`
print at the head you read.

- **What happened.** The first fresh-clone run of the full tier at the
  wave-8 contents (step 4 of D107) was not green: one test failed,
  `tests/test_v22_missing_cells_e2e.py::test_wait_bound_makes_the_wrapper_send_no_request_inside_a_stated_closed_window`.
  The same test passed in the integration clone. No receipt of that run was
  committed, and the order was restarted from step 1 after the change below,
  as D107 requires after a change outside `results/ci/`.
- **Cause.** Journal timestamps have a resolution of one second, and an
  episode of the usage window is live unless a request succeeded strictly
  after its last statement (D138). Since D138 a real run reads the
  journalled statement before anything else. In the failing run the refusal
  and the last, answered probe of the test fell in one second, so the
  answered probe did not read as later and the run was refused. This is the
  hazard the wave-7 integration met in the neighbouring test of the same
  file (D130).
- **Change to the test.** The test waits out the second before its last
  run. No assertion is changed, added or removed. The strict comparison in
  `scripts/v22_missing_cells.py` is not changed: inside one second the
  order of a refusal and an answer is not known, and reading the window as
  still closed sends no request.
- **Change under `results/ci/`.** D141 says the pushed-head entry of wave 8
  is added after the push of step 3. With an entry present, a test of D133
  that renders a wave-8 record into a scratch directory reached a line of
  `results/ci/closing_record.py` that assumed the record is inside the
  repository, and raised. That line now names such a record by its own
  path; git then answers that no commit holds it. Records inside the
  repository, the archived ones included, render byte for byte as before
  (`results/ci/closing_record.py --check`, with `--wave w4` and `--wave w7`).
- **What this does not show.** The wait removes one way for the test to
  fail; it is not evidence about the provider's window. The controller's
  behaviour inside one second of a refusal has still met no real reset.

Reversal clause: revert the commit that adds the wait to restore the test
as the lane wrote it; it then fails whenever its three runs fall in one
second. Revert the change to `results/ci/closing_record.py` to restore the
line; the D133 test named above then raises while wave 8 has a pushed-head
entry. Either reversal outside `results/ci/` restarts the D107 order.

## D143 — wave-8 closing order: the runbook tests carry a committer identity; the hosted jobs had none (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. Like D142,
this entry does not say the wave-8 head is closed: read
`make release-closure-check` and `make closure-verify CLOSURE_WAVE=w8` at the
head.

- **What happened.** In the second walk of the D107 order (after D142) the
  fresh-clone run of the full tier on this machine was green, and both
  hosted jobs on the same contents were not: thirteen tests of
  `tests/test_closure_runbook.py` (D133) failed in each. No receipt of that
  walk was committed.
- **Cause.** `results/ci/closure_runbook.py` commits with the identity git
  finds, as a real closing run does. The scratch repositories of these
  tests had none of their own: the helpers they share with other tests pass
  an identity in the environment of each of their own git calls, which the
  runbook's commit does not see. A machine with a configured identity
  passes; the hosted runner has none and git refused the commit. The lane
  of D133 was never run on a hosted runner, and the integration merged it
  on its local evidence.
- **Change.** The fixture of these tests sets a name and an address in the
  scratch repository's own configuration. No assertion is changed and
  `results/ci/closure_runbook.py` is not changed. With git told to use a
  configured identity only, the tests fail without the change and pass
  with it; that is a reproduction on this machine, and the hosted receipts
  at the head are the evidence about the runner.
- **What this does not show.** That the runbook behaves well in a real
  clone without an identity: there it stops at its first commit with git's
  message, and that path has no test.

Reversal clause: revert the commit that adds the two configuration lines;
the thirteen tests then fail wherever git has no identity. The reversal is
outside `results/ci/` and restarts the D107 order.

## D144 (wave-9 lane `fp-blind-packet-completion`) — POST HOC: both rater packets of the false-positive review are built with real scan images and checked by programs; the answer sheet gets a schema, the item order and the redaction get consistency checks, a packet becomes one archive with one hash, and every check has a control that shows it can fail; no reviewer has a packet and there is still no human verdict (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no shard, no sealed result input and no earlier entry of this
file. No file of `fp_protocol.INSTRUMENT_FILES` and no issued file is edited,
so the D116 pin and protocol hash are the ones committed. No episode was run
or rescored and no reported number changes. Numbers are not repeated here;
`results/v22/fp_audit/packet_completion/` and
`results/v22/fp_audit/machine_dry_run/PACKET_RECEIPT.json` hold them.

- **What was open.** D116 and D137 both left "no role packet with real scan
  images": `PACKET_RECEIPT.json` was absent because the pinned Tesseract was
  not at hand. The wave-8 verifier lists "no human FP verdict" as open by
  design; this entry does not close that and cannot.
- **The receipt of D137, now written.** `make fp-packet-receipt` was run once
  on the shared machine with a Tesseract build that reports the pinned
  version: the worlds of both sheets were regenerated, both packets built,
  compared with the digest the protocol manifest expects, damaged in each
  listed way and verified again. `PACKET_RECEIPT.json` and `.md` are that
  run's record. `scripts/fp_machine_dry_run.py` changes in one function only:
  its page now says which of the two states (receipt absent, receipt present)
  holds; the receipt code is as D137 wrote it. The test that asserted the
  receipt's absence now asserts its presence, and a new test asserts the
  absent wording in a tree without it. That is a change of a test's
  expectation to a new committed state, not a loosening: with the receipt
  present `verify` fails unless it is current and ok.
- **New script, `scripts/fp_packet_completion.py`.** Five additions, each
  with controls recorded beside it.
  1. *Answer-sheet schema.* `ANSWER_SHEET_SCHEMA.json` is a JSON Schema of a
     row and of the attestation, generated from the constants of
     `scripts/check_v22_fp_verdicts.py`, which stays the intake check. A
     blank sheet and a placeholder sheet must be accepted by both; each of a
     list of defects must be refused by both. Where the schema is stricter
     than the intake check, the file lists it.
  2. *Order.* The issued order is recomputed as the hash rank of D064, the
     reliability sheet is checked to be the primary one with rows left out,
     and the association of position with each column a reviewer sees and
     each column of the key is measured by a fixed set of permutations, with
     the order sorted by that column as the control. The p-values are
     reported and **not gated**: the order was issued before this check
     existed and is not redrawn. A small p in that table stays in the table.
  3. *Redaction consistency.* The view is the issued text with a front part
     removed, a second pass changes nothing, an item on both sheets reads
     the same on both, and a file expected in both packets has the same
     expected bytes.
  4. *Scan images and text, with the packets at hand.* Every image's chunks
     and checksums are parsed; a text, time or EXIF chunk, an arm name or a
     local path in the bytes is a problem; every page and handout is
     searched for a local path and for a value of the key's arm, cell,
     category and stratum columns. Damage of each kind is applied to a copy,
     must be reported, and is undone.
  5. *One file per packet.* `archive` writes a packet as one tar file whose
     bytes depend on the files only; `unpack` refuses a member that leaves
     the directory, a link, a wrong hash, the other rater's archive and a
     packet that does not verify. One hash per packet is recorded; no
     per-page hash (D102).
  `LIVE_PACKET_CHECKS.json` is the record of items 4 and 5 on the two packets
  of the receipt run. `OFFLINE_CHECKS.json` (items 1 to 3) is recomputed from
  committed files by `--check`.
- **Reading the records.** `fp_packet_completion.py verify` recomputes the
  offline files, checks that the live record is about the protocol hash, pin
  and packet digests as committed and that its verdict follows from what it
  lists, and fails on an item id or a code in the directory.
  `tests/test_v22_fp_packet_completion.py` compares the committed offline
  files byte for byte and edits the live record in ways that must each be
  refused. Targets: `fp-packet-completion`, `fp-packet-completion-check`,
  `fp-packet-completion-verify`, `fp-packet-completion-live`;
  `fp-packet-receipt` gains `OUT=` to keep the packets.
- **What this is not.** No verdict and no guess was entered by a person, and
  none is committed from a program. Every placeholder code is a function of a
  fixed string and an item id, written in a temporary directory under an id
  that starts with `dryrun_`, which the intake checker refuses in the
  repository's verdict directory. `verdicts/` and `reconciliation/` hold no
  reviewer file and `fp_audit.json` still says `not_done`. Nobody read a
  packet. The records are evidence of nothing about a claim or an arm, and
  not evidence that a reviewer cannot tell the origins apart (D092 and D102
  measure that). The schema and the archive are not steps of the protocol:
  no handout names them, and making them steps moves the protocol hash and
  needs its own entry.
- **Limits.** One run on one machine with one Tesseract build; it does not
  show that another machine produces the same images, only that the packet
  check would say so if it did not. The packets and archives are not
  committed, so the archive hashes can be reproduced only by rebuilding the
  packets. The byte search of an image does not read pixels: what is printed
  on a scanned document is the evidence and is not searched. The script
  opens `sheets/key.csv` for the order statistics and for the values it
  searches for; it writes aggregates only, and whoever runs it is the
  coordinator, not a rater. The schema reader implements only the keywords
  the schema uses and refuses any other. `scripts/rebuild_v22.sh` does not
  run this script, so `results/v22/WRITERS.json` is untouched.
- **Left to the integration.** `results/v22/fp_audit/machine_dry_run/README.md`
  changed and two files were added there, and files of the release layers
  list that directory: the release index and the Hugging Face folder are to
  be refreshed in the closing order, not here. The decision-range macro and
  tag statement (`scripts/provenance_consistency.py build`) are not rebuilt
  in the lane. If another wave-9 lane also took D144, one is renumbered and
  `DECISION` in `scripts/fp_packet_completion.py` set, then
  `make fp-packet-completion` and, with the packets rebuilt,
  `make fp-packet-completion-live`; or the live record's `decision` is
  refused by `verify`, which is the intended behaviour.

Reversal clause: delete `scripts/fp_packet_completion.py`,
`results/v22/fp_audit/packet_completion/`,
`tests/test_v22_fp_packet_completion.py`, the four Makefile targets and
`docs/W9_FP_PACKET_COMPLETION_REPORT.md`; delete `PACKET_RECEIPT.json` and
`.md`, revert the one function of `scripts/fp_machine_dry_run.py` and the
test that reads the receipt, and run `make fp-machine-dry-run`. D137 is then
as it was, with the receipt absent. If a record here is found to pass with
one of its controls failing, it is withdrawn by a dated entry and not
edited. If an instrument file changes, the protocol hash moves and `verify`
fails until both live runs are repeated; that is not a reason to loosen it.

## D145 (wave-9 lane `observe-final-receipt-closure`) — POST HOC: the hosted run of the wave-8 final head is stored and reconciled with the slot receipts of the commit before it; a stale or mismatched run, receipt or slot is refused; nothing historical is rewritten and the wave is not archived (2026-12-02)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No episode was run or rescored,
no provider was called, and no registered point, interval, decision or
status changes. No number is repeated here: every count, digest, commit and
run id is in the generated `results/ci/final_head/w8/FINAL_HEAD_EVIDENCE.md` or is
printed by the commands named below. Nothing was tagged, deposited,
submitted, uploaded or opened as a pull request.

Context. The wave-8 verifier found the head ready and listed, as not
blocking: the hosted run of the last pushed commit is green and is not stored
by `observe-final`; the receipts are of an earlier commit with the same
contents outside `results/ci/`. Both halves follow from the closing order
(D107): the receipts are run on one commit, the commits that add them, the
closing record and the closure record change `results/ci/` only and come
after it, and the workflow runs once more on the last of them, after the
push. `receipt_index.py observe-final` stores such a run for an archived wave
only, stores whatever the run uploaded and refuses nothing; wave 8 is the
open wave and archiving it is a step of the next integration, not of a lane.

- **What is added.** `results/ci/final_head_evidence.py`, with a branch, a
  commit id and a run id pinned per wave (`FINAL_HEADS`; one entry, wave 8).
  `fetch` (`make ci-final-head`, needs a token) reads the pinned run, every
  run listed for the commit, the artifacts and the remote head of the
  branch, and writes everything or nothing. `check`
  (`make ci-final-head-check`) repeats every rule from the stored files and
  from git objects of the pinned commits, with no network and nothing read
  from HEAD or from the slot in the working tree.
- **What it refuses.** A run of another commit or branch, or started by
  another workflow file; a run that is not completed, not a success, or has
  a job or workflow step that is not; any other run of the commit that is
  not a completed success; a remote branch that no longer points at the
  pinned commit; a hosted tier with no unexpired artifact named for the
  commit; downloaded bytes that are not the digest the API gives; an
  uploaded receipt that names another commit or tier, is not green, or is
  about other contents; slot receipts at the pinned commit that are absent,
  not green, name more than one commit, name a commit that is not an
  ancestor, or whose commit differs from the pinned one outside
  `results/ci/`; and a hosted receipt that disagrees with the slot receipt
  of its tier on the step list, a step status, the number of tests collected
  or the frozen base. A second `fetch` is refused: an observation is made
  once. The slot receipts offered as the run of the final head (same
  contents, green, the earlier commit) are refused as stale; that case is a
  test.
- **What was run.** One `fetch` of the wave-8 pin, on the lane's machine,
  with the remote branch at the pinned commit. It was accepted and wrote
  `results/ci/final_head/w8/final_push_observation.json`, the two uploaded receipts
  under `results/ci/final_head/w8/final_push/` byte for byte, and the generated
  `FINAL_HEAD_EVIDENCE.json` and `.md`. The commit that adds them adds files
  under `results/ci/` and changes none.
- **Layout.** The stored files are under `results/ci/final_head/w8/`, not
  `results/ci/w8/`: that directory is the archive's and an existing test
  requires it to be absent while the wave is open. The observation and the
  receipts have the file names and the keys `observe-final` writes, so
  `receipt_index.final_observation` reads them unchanged when pointed at
  that directory (`tests/test_final_head_evidence.py` calls it so); an
  integration that archives wave 8 with that commit as its integrated head
  can copy them. The two reconciliation files are beside them and are read
  by nothing else.
- **What this does not do or show.** It does not archive wave 8, add an
  entry to `ARCHIVE` or `WAVES`, or change the slot, `W8_CLOSING.md`,
  `INDEX.json`, `results/ci/README.md` or an archived file; the closing
  record still says its hosted run "is not fetched here", which was true
  where it was rendered. It derives no state of the wave and adds no receipt
  to it: the stored run is a second run on the same contents. It is not a
  step of a tier, of `make validate` as a target, or of
  `closure-verify`; it runs inside the test step. It says nothing about HEAD
  or any commit after the pinned one: this lane's own commits change files
  outside `results/ci/`, so the wave-8 receipts are not about this lane's
  head and the lane does not say they are. The local receipt has no
  counterpart in a hosted run and is reconciled only as a slot receipt. The
  other items of the verifier's list are untouched.
- **Not run by the lane.** The full test suite, `make validate`, a
  fresh-clone receipt, the paper preflight. Run by the lane:
  `tests/test_final_head_evidence.py`, `tests/test_receipt_archive.py`,
  `make ci-final-head-check`, `make ci-archive-check`, the append-only
  gate, the frozen gate, the provenance consistency check, lint and the
  privacy gate; what each printed is in the lane's report, not here. The
  frozen gate finds the frozen paths identical to every base and to the
  wave-8 head, and fails on one thing the lane leaves to the integration:
  the list of frozen bases does not yet end at the wave-8 head.

Reversal clause: delete `results/ci/final_head_evidence.py`,
`tests/test_final_head_evidence.py`, the two Makefile targets, the section
of `docs/CI-COVERAGE.md` and the files under `results/ci/final_head/` that the lane
added. Nothing else reads them; the verifier's item then stands as it was
written. If the next integration archives wave 8 it may keep the
observation and the two receipts, which are the files `observe-final` would
write, and drop the script.

## D146 (wave-9 lane `hf-proof-attack-vacuity`) — POST HOC: the vacuous control of the stale-release attacks starts from a refused state; the attacks on git's answer no longer depend on whether the committed proof lags; the offline proof is measured again from the commit the index names; a lagging row says how far (2026-12-02)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No episode was run or rescored,
no provider was called, and no registered point, interval, decision or
status changes. No number is repeated here; every count, digest and commit
is printed by the commands named below from the committed files. Nothing
was tagged, deposited, submitted, uploaded or opened as a pull request.

Context. The wave-8 verifier's report lists two items as not blocking.
`make hf-readiness-attacks` exited non-zero on one line,
`proof_older_with_the_same_builder`, marked `vacuous`. And
`make hf-readiness` read one row as `lagging`: the package section of
`results/release/hf_offline_proof.json` was about an earlier commit than
the index names. This entry is about those two items and nothing else.

- **Why the control was vacuous.** It was written in D140 as a line of the
  attack list whose change is nothing and whose expected status is
  `lagging`. On a tree whose committed proof lags, the row is `lagging`
  before and after, so the line shows nothing, which is what `vacuous`
  says. It could not have been otherwise: a line that changes nothing has
  no state to move from.
- **A second defect, found while measuring again.** The three attacks on
  what git says about the proof's commit (another line of work, a builder
  that changed, a commit the clone lacks) and the control were applied
  without moving the proof's commit. When the committed section names the
  index's own commit, the row holds without asking git, so none of the
  four could be seen. That state is the one `make hf-offline-proof`
  leaves until the next `make release-refresh`. It was reached in this
  lane: with the receipt measured again and the script of D140 unchanged,
  the command reported those four lines as not seen. The test of D140
  would have failed on such a tree for the same reason.
- **Change to `scripts/hf_readiness.py`.** The list has two kinds of line.
  An attack starts from the committed files and its row must refuse it. A
  control names a refused state, which the script sets up on the copy;
  the control then removes the cause and the row must accept it. Its
  status before is the status in that refused state, so it moves whatever
  the committed files say, and a control whose starting state is not
  refused is itself reported `vacuous`. `proof_older_with_the_same_builder`
  is such a control now (a builder that changed between the two commits,
  then the same builders again), and one control is added (a lagging
  proof measured again from the index's commit with the manifest's
  digest). The three attacks on git's answer first put the proof at
  another commit than the index's when it is not already. No attack is
  removed, renamed or given another expected status; the test file holds
  their names and requires each to be made and refused. The command
  prints attacks and controls on separate lines and exits non-zero on a
  line that is vacuous, not seen or not applicable, as before.
- **The proof measured again.** `make hf-offline-proof` was run once in
  this lane (its recipe, with the interpreter of an existing environment,
  on two cores). `measure` builds the folder from the commit the
  committed index names, so the package section is now about that commit
  and `make hf-readiness` reads the row as `holds` at this lane's head.
  The four builder hashes the receipt names are unchanged, and
  `scripts/hf_readiness.py` is not one of them.
- **Why the row will read `lagging` again, and what it then says.** The
  receipt and its note are source paths under D107, so the commit that
  carries a measurement has another source than the commit that was
  measured; the next `make release-refresh` names the later one. D140
  advised running the command before the source commit of the closing
  order. That gives a section about the previous index's commit, a lag of
  the whole wave, and it is what the verifier read. A `lagging` row now
  says which case it is. `lag minimal`: the two commits differ, in source
  paths, only by the two files the command writes; no receipt can be
  closer while it is a source path. Otherwise the row counts the other
  source paths that moved, names the first, and says whether the audited
  folder and the index's have one commit-invariant digest. The status,
  the verdict and the exit code of `make hf-readiness` do not change with
  the lag, and the gate's requirement (the audit of the folder built from
  the index's commit on the operator's machine) is unchanged.
  `docs/HF_UPLOAD_RUNBOOK.md` states the order that gives the minimal lag.
- **Tests.** `tests/test_hf_readiness.py`: the attacks of D140 by name;
  controls start from another status than the one they end in; the old
  form of the control is kept as a fixture and must be reported vacuous
  and fail the command; attacks and controls are seen with the proof at
  the index's commit and at an earlier one; the lag is read from a
  scratch repository with the shape of the closing order; the two files
  the proof writes are in no layer of D107.

Not shown, and what remains. The order that gives the minimal lag was not
walked on the real tree; only its reading is tested, on a scratch
repository. The receipt is still a source path: making it a layer of D107,
like the cross-gzip receipt, would let it be about the index's commit at a
closed head, and that is a change to `scripts/release_ordering.py`, which
both receipts hash; it is not made here. The attack list is still the one
written in the script, and a state it does not name is not covered. This
lane ran its own test file, `tests/test_hf_offline_proof.py`, the linter on
the two files it edits and the cheap gates named in its report; it ran no
full suite and no closing order. Its head is not closed under D107: a
script, a test, a note and a receipt changed, so the indexes describe an
earlier source, and after the integration's `make release-refresh` the row
reads `lagging` with whatever lag the integration's order leaves. The
PDFs, the arXiv manifest and the paper preflight were not rebuilt.

Reversal clause: revert the commits of this lane to `scripts/hf_readiness.py`,
`tests/test_hf_readiness.py`, `docs/HF_UPLOAD_RUNBOOK.md` and the Makefile
help line; the control is then a line that changes nothing, and the command
exits non-zero on a tree whose proof lags and reports four lines as not
seen on a tree whose proof does not. Reverting the commit that measures
the proof again restores the receipt and note of the wave-8 head; the row
then reads `lagging` at this head. Neither reversal touches D079, D089,
D095, D107, D114, D129 or D140.

Wording, same entry and same day, before the lane's branch was pushed. The
heading and the third item above say a control starts from a refused
state. That is exact for `proof_older_with_the_same_builder`, whose
starting state the row reads as `stale`. The added control,
`proof_measured_again_at_the_index_commit`, starts from `lagging`, which
the verdict accepts, and ends in `holds`. What the script requires of
every control is that its row has, in the starting state, another status
than the one the control ends in; the test file asserts both pairs of
statuses by name. The script's comments, the runbook and the Makefile help
line say it that way. No behaviour changed with this paragraph.

## D147 — the one-second tie of the usage-window guard is kept and stated; the verdict reads every live episode; a skip no receipt differs in is a gate failure in the archive (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
no journal row was written, and no registered point, interval, decision or
status changes. The plan, the resume manifest, the controller's files and
the skip reconciliation are the same bytes
(`scripts/v22_missing_cells.py plan --check`,
`scripts/v22_missing_cells_controller.py all --check`,
`scripts/skip_reconciliation.py --check`). The two generated files that
carry the number of the last decision
(`paper/tables/provenance_macros.tex`,
`results/provenance/tag_statement.json`) are not rebuilt in this lane: the
integration renumbers the wave's entries (D067) and rebuilds them with the
arXiv manifest that hashes the first, so `make provenance-gate` reports both
as stale on the lane's branch. This entry answers notes 5 and 6
of the independent verifier of the wave-8 head; neither was blocking.

- **Note 5, the tie: kept, and the reason is now in the code.** `ts_utc` is
  a time cut to the whole second. Cutting never inverts an order, so two
  stamps that differ prove which event came first, and two equal stamps
  prove nothing. An episode therefore ends only on a success stamped
  strictly later than its last statement (D138), and a success stamped in
  the same second leaves the window stated closed. The comparison in
  `scripts/v22_missing_cells.py` is not changed. The order of the rows in
  the journal is not used to break the tie: the stamp is taken before the
  write, and invocations on other cells append to the same file, so row
  order is not event order. What the tie costs is one probe answered in a
  later second; what the other reading could cost is a launch inside a
  window the provider had just called closed. The wait D142 put in the
  end-to-end test stays: it is the test meeting this rule, not a defect of
  the rule.
- **Found while writing the tests, and changed: the verdict read one
  episode.** Since D138 the launch verdict was taken from the binding
  episode alone, the live episode whose interval ends last. An episode with
  a wide interval ("weekly", stated to the hour) whose interval has begun
  reads as `statement_expiring`, which does not refuse; a second live
  episode with a narrow interval inside it ("5-hour", stated to the minute)
  could still state its window closed, and a real run was let through.
  `window_verdict` now reads every live episode: closed while any of them
  states its window closed, expiring while none does and some interval has
  not ended, expired when all have ended. The verdict is never less cautious
  than before and is the same whenever one episode is live. `statement_gate`
  names the refusing window under `closed_window` when it is not the binding
  one; its other fields, `binding_statement`, the bounded wait and the
  resume schedule are unchanged. No committed statement is in that shape, so
  nothing recorded would have been decided differently.
- **Also changed: the order statements are taken in is total.** Two
  statements of one window in one second with one stated duration and
  different resolutions (a row, and a probe read with its `retry-after`
  header) were taken in the order of the files, and the interval of an
  episode with a conflicting statement could depend on that order. They are
  now ordered by resolution, source and window after time and duration. The
  order makes the result a function of the set of statements; it does not
  say which statement is right.
- **What is not changed and is a stated limit.** The instants compared with
  the clock are the stated ones. A statement stamped to the second was made
  up to one second after its stamp, so a boundary of an interval can be
  read up to one second early. No second is added: it would move every
  interval in the committed plan, and the resolution the provider states is
  never below one second.
- **Note 6, the skips: the difference is correct, and one hole behind it is
  closed.** The local fresh clone fetches the commit, the frozen base and
  the tags; the hosted checkout fetches every branch. Tests that need two
  files only another public branch holds skip in the first and run in the
  second (cause `closure_object_not_fetched`, axis `clone`, D127), and git
  agrees with each receipt: `make skip-explain` on the three receipts of the
  slot prints it, and the generated reconciliation will carry it once the
  wave is archived. That is why the counts differ and why the gate passes.
  D127 reconciles differences only: a test that every receipt of one content
  skipped is no difference, and no command failed on it. If the hosted
  checkout stopped fetching every branch, the same tests would skip in all
  three receipts and the gate would stay green. `execution_cover` in
  `scripts/skip_reconciliation.py` now says, per content hash, which
  receipts ran each test some receipt skipped; the gate fails on an archived
  test that every receipt of its content skipped under a cause that may
  differ between receipts. A skip the content decides is reported and does
  not fail. The slot is not held to it, because the local receipt is
  committed before the hosted ones exist; `explain` prints the cover for any
  receipts. The archive as committed has no such test, and the rendering is
  unchanged.
- **Tests.** `tests/test_window_tie_semantics.py` and
  `tests/test_skip_execution_cover.py`: generated cases from a seeded
  `random`, no model call, no credential, no clock. Each of the following
  changes to `scripts/v22_missing_cells.py` was made by hand and makes at
  least one of them fail: `>` to `>=` in the episode, the same in `state`,
  the verdict taken from the binding alone, the old partial order. The two
  files and the existing files of the guard and of the reconciliation were
  run one at a time; the full suite and the closing order were not run in
  this lane.
- **What this does not show.** Nothing about the provider's window: every
  case is generated, and the guard has still met no real reset. `ran` in the
  cover means collected and not listed as skipped by a receipt; a receipt
  names its skipped tests and counts the rest, so it is not a statement
  that the test passed, and a receipt of a tier that collects fewer tests
  would be read as having run them.

Reversal clause: revert the commit that changes `window_verdict`,
`statement_gate` and the statement order to return to the binding-only
verdict of D138; the tests of the shorter window and of the order then fail
and are reverted with it, while the tests of the strict comparison stand on
their own. Revert the commit that adds `execution_cover` to return the skip
gate to D127; neither reversal changes a generated file. The strict comparison
itself is D138's and is reversed there, not here. Any reversal is outside
`results/ci/` and restarts the D107 order.

## D148 (wave-9 lane `closure-fixedpoint-hardening`) — POST HOC: the D133 closing order gets a wrapper that lets one integrator walk it, keeps a failed walk as failed evidence, derives the pushed-head entry once and writes the closing outcome where the integration report can name it; shown by dry-run negative controls only; no closing run was made with it (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. No receipt was
run, fetched or committed, and this entry does not say that any head is
closed.

- **Why.** The wave-8 verifier report
  (`hillclimb-notes/w8-reports/malha-verifier.md`, outside this repository)
  lists as not blocking: the closure took three walks and no receipt of a
  failed walk is committed (7); two integrator sessions shared one clone and
  one ran `git stash` and `git stash pop` in the other's worktree (8); the
  tracked `docs/W8_INTEGRATION_REPORT.md` does not state the closing outcome
  (9). D141 and D143 also record that the pushed-head entry of
  `results/ci/closing_record.py` was typed by hand, once per walk.
- **What is added.** `results/ci/closure_fixedpoint.py`, four Makefile
  targets (`closure-fixedpoint-plan`, `-run`, `-check`, `-stanza`),
  `docs/CLOSURE_FIXEDPOINT_RUNBOOK.md`, a paragraph in
  `docs/RELEASE_ORDERING.md`, and `tests/test_closure_fixedpoint.py`.
  `results/ci/closure_runbook.py` is not changed: each of its steps is still
  run by its `run_step` and judged by its `plan`, in its order, and a test
  holds that.
  - *One integrator.* A writing call needs a session name and holds a lease
    created exclusively in the git common directory, plus a kernel lock for
    the length of the call. A stash entry in the clone, a head that does not
    descend from the one the lease last saw, and an origin branch that is
    not in the history of HEAD are refused before anything runs.
  - *Failed walks.* `results/ci/walks/<wave>.jsonl` is a hash-chained ledger
    with no clock time. A command of the order that exits non-zero is a row;
    the receipt a failed local run left in the slot is copied under
    `results/ci/walks/<wave>/walk-<n>/`, named by its hash, and committed
    there, never in the slot. A hosted run that completed without success
    is recorded by its run id.
  - *One pushed-head entry.* The entry is the commit origin holds after
    step 3, checked to be an ancestor of HEAD with HEAD's contents outside
    `results/ci/`. A duplicate wave, two waves on one commit, a commit
    entered before, and a head that already carries an entry for these
    contents are refused. A second call makes no second commit.
  - *The outcome.* `results/ci/<WAVE>_CLOSING_OUTCOME.md` is rendered from
    the ledger before the receipts are committed, so the step-5 record names
    it by hash. The integration report carries, in its source commit, a
    fixed stanza that names that file and the check. A walk is not opened
    without the stanza.
  - *Fixed point.* `closure-fixedpoint-check` exits 0 only when every step
    holds; at that head a further run does nothing.
- **A choice that is not what the finding literally asks.** Finding 9 asks
  for the outcome in the tracked report. It is not typed there, because the
  report is source: an edit after the receipts restarts the order. A test
  shows that, and shows that a file written under `results/ci/` after step 5
  makes the step-5 record be about another tree. The report states where the
  outcome is and claims none of its own.
- **Evidence, and its limit.** The tests run in scratch repositories with
  every command of the order replaced by a function that writes what the
  command writes. They are negative controls of the wrapper. They are not
  evidence that a real closing run passes, that `make fresh-receipt` or
  `make ci-fetch` leave what the stand-ins leave, or that the lease holds
  against a person typing git or a second clone. The script was never run
  against a real head with `--apply`. The full suite was not run in this
  lane; the integration runs it.
- **What stays open.** The wave-8 head is not a fixed point of this script
  (no ledger, no outcome file, no stanza in its report) and is not made one:
  `docs/W8_INTEGRATION_REPORT.md` is not edited. Red hosted receipts are not
  fetched; the row holds run ids only. Archiving a slot stays a person's
  edit. `observe-final` is another lane's subject.

Reversal clause: delete `results/ci/closure_fixedpoint.py`, its test, its
runbook, the four targets and the paragraph in `docs/RELEASE_ORDERING.md`.
`closure_runbook.py` closes a head as before. A ledger, an outcome file or
failed evidence committed by a later wave under `results/ci/walks/` stays as
history. The reversal touches `tests/`, `docs/` and the Makefile, which are
source, and restarts the D107 order.

## D149 (wave-9 lane `adversarial-release-paper-audit`) — POST HOC: the wave-8 integrated head read against its own claims; the head stands as closed; the runbook no longer commits an index that does not hold; the typed v2.1 figures and the paper's date line get a test each (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. What was read, what was run and what was not is in
`docs/W9_ADVERSARIAL_AUDIT.md`; no count is repeated here.

- **Why.** The wave-8 verifier's report is `ready` with no blocking
  finding. This lane was asked to read the same head as an opponent would:
  the release order, index commits that look like duplicates, typed
  numbers, the framing of negative and exploratory results, the Hugging
  Face and arXiv packages, the skip counts and the owner's open items.
- **Three consecutive `index` commits.** In the second walk of the wave-8
  closing order, `d97299c91`, `a2a229739` and `43d207c40` carry one message
  and have no source commit between them. Each index names the commit
  before it as its source commit, so the second and the third index an
  index commit. The committed plans of the first two carry one blocker: the
  source commit was not on the remote. `results/ci/closure_runbook.py`
  committed the paths of a step before it asked whether the step held, so
  an index with a blocker was committed, HEAD moved, and the next call
  indexed the new HEAD. D133's sentence "each step is done when the scripts
  say so" was true of what the runbook reported and not of what it
  committed. The closed head is not affected: the third walk pushed its
  source commit first and has one `index` commit over a source commit. D142
  and the wave-8 report do not mention the three commits; this entry is the
  record of them and no earlier entry is edited.
- **What changes in the runbook.** After the command of step `index` and
  before the commit, the runbook reads the index layer as
  `scripts/release_ordering.py` does. If it does not hold, the call is
  refused, nothing is committed and nothing is reverted, so HEAD is still
  the commit to index and the same call succeeds once the cause is removed.
  No check is relaxed, no step is skipped and no other step changes. The
  file is under `results/ci/`, so no content hash moves by it; the test is
  outside and is a source change.
- **Typed v2.1 figures.** The BRL figures and the episode count of the
  README's v2.1 block and of the abstract's second paragraph were typed by
  hand and read by no test. Each agrees with `results/v2/analysis.json`.
  `tests/test_v21_typed_figures.py` holds them to that file. No figure
  changed.
- **The paper's date line.** It ended with 30 November 2026, and
  `CITATION.cff` and `.zenodo.json` carried that date, while the text cites
  entries dated 1 and 2 December by number. The line now also names
  2 December 2026 as the date until which post hoc sections were added, the
  two metadata files carry that date, and `tests/test_paper_date_line.py`
  holds that the last date of the line is not earlier than the newest
  decision the text cites. The date is read from this log, not chosen.
- **Left as found, with reasons in the audit note.** The vacuous control
  and the lagging row of `scripts/hf_readiness.py`; the skip counts, which
  reconcile; the framing, where no overclaim was found; the arXiv manifest,
  which agreed with the tree at the wave-8 head.
- **What this does not show.** That a real closing run behaves as the
  stubbed one does. That the committed PDFs carry the new date line: they
  are not rebuilt in this lane, and neither are the arXiv manifest, the
  preflight, the release indexes, the offline proof or the cross-gzip
  receipt, so `make arxiv-check` and `make paper-preflight-check` are
  stale on this branch until the integration rebuilds them. Only the
  decision-range macro and the tag statement are regenerated
  (`scripts/provenance_consistency.py build`). The suite was not run. If
  the integration renumbers this entry, the lane name in the heading
  identifies it, and the comment in `results/ci/closure_runbook.py`, the
  docstrings of the two new test files and of the new control, the
  paragraph in `docs/RELEASE_ORDERING.md` and
  `docs/W9_ADVERSARIAL_AUDIT.md` follow the new number.

Reversal clause: remove the block of `run_step` in
`results/ci/closure_runbook.py` that reads the index layer before the
commit, and its control in `tests/test_closure_runbook.py`; the runbook is
then what D133 left, and it commits an index that does not hold. Delete
`tests/test_v21_typed_figures.py` to leave the v2.1 figures unread again.
If the owner dates the draft otherwise, change the `\date` line,
`CITATION.cff` and `.zenodo.json` together by a dated entry;
`tests/test_paper_date_line.py` fails only on a date earlier than a decision
the text cites, and deleting it restores what the preflight alone holds.
Every reversal outside `results/ci/` restarts the D107 order.

## D150 (wave-9 lane `h5-counterfactual-decomposition`) — POST HOC: the registered H5 margin is split, world by world, into a parser term and a residual; normalising the stamp alone, excluding the date class and the tolerant floor of D065 give the same residual in every world; the semantic slice is the agent's own recovery against a rule that recovers nothing, and its recall there is lower under the rewording (2026-12-02)

Post-freeze entry, exploratory, continuing D058, D065, D086 and D126. No frozen
file is edited: nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`,
`AGENTS.md`, `taxonomy.json` and no sealed result input.
`results/v22/episodes_v22.jsonl`, `registered_analysis.json`,
`h5_decomposition.json`, the two files under `results/v22/posthoc_date_floor/`
and `results/v22/posthoc_h5_depth/h5_depth.json` are read and hashed, not
written. No episode was run, rerun, dropped or rescored, no world was read, and
no agent or API was called. The registered H5 contrast, its interval, its
Holm-adjusted p and its reading are unchanged, and so is every number D058,
D065, D086 and D126 reported; D126 and its script are not edited. Every reading
below is a field of
`results/v22/posthoc_h5_counterfactual/h5_counterfactual.json` (written by
`scripts/posthoc_h5_counterfactual.py`); the artifact is cited instead of the
value, and this entry carries no result figure. If the integration renumbers
this entry, the lane name in the heading identifies it, and `DECISION` in the
script, the `SPECS` entry in `scripts/check_h5_depth_chain.py`, the Makefile
help lines and the comment in the rebuild script follow the new number.

- **Why.** Two explanations of the registered margin have been in the tree
  since D058: the frozen floor's stamp pattern stops matching the reworded
  date format, and the agent reads what a keyword rule cannot. D058 showed
  the contrast without the date class, D065 measured a floor that parses the
  new stamp, D126 took the cell apart by defect. Each is one view; none puts
  the two explanations in one account on the same resamples, so no artifact
  said how much of the margin is the parser, with an interval, or whether the
  three views are three measurements or one.
- **Normalisation only** (`normalisation_only`). The stamps of the injected
  date defects are rewritten to the slashed form by a table of month
  abbreviations typed in the script, and the frozen pattern (quoted, and
  required to be the literal in `src/malha/eval/arms.py`) and the frozen
  predicate are applied to the result. `stamps.reworded` counts the stamps
  the rule fires on as printed and after the rewrite, and on how many defects
  the rule after the rewrite agrees with what the D065 floor found in the
  worlds; `stamps.original` is the control on the original wording, where the
  rewrite must change nothing. The build stops unless the rewrite takes the
  rule from no reworded stamp to every one, agrees with the D065 floor on
  every defect, and changes no original stamp. So the one thing between the
  frozen floor and these defects is how the month is written; the rest of
  its predicate holds on them as it stands.
- **The margin as a sum** (`normalisation_only.decomposition`). In every
  world, exactly (asserted in Decimal): registered margin = parser term
  (frozen floor minus tolerant floor) + residual (tolerant floor minus
  agent), and residual = recall on the date class + recall on the semantic
  classes + recall on the classes that were not reworded + false positives.
  Each term has the interval a registered contrast gets, and all are read
  off one resampling stream that is first required to reproduce the
  registered interval. `terms` holds them; `shares` holds the parser term
  and the semantic recall term as ratios of the margin with percentile
  intervals; `joint_resamples` holds in what share of the resamples the
  residual is positive and the semantic term exceeds the parser term. The
  build stops unless: the parser term excludes zero and its point is larger
  than the registered margin; the residual is not resolved with a negative
  point; the semantic recall term is positive and the term for the classes
  that were not reworded is against the agent; and the upper end of the
  semantic term's ratio to the parser term is below one.
- **What the share does not say.** The interval of the parser term's share
  of the margin is a field (`shares.parser_term_over_registered_margin`),
  and so is the share of resamples in which it reaches one. Read them
  before writing "the whole margin is the parser": the point says so, the
  resamples do not all say so. The only guard on that interval is that its
  lower end is above one half.
- **Class excluded** (`class_excluded`). Removing the date class from both
  arms (D058) and repairing the parser in one (D065) are compared world by
  world: `against_normalisation_only` counts the worlds in which the two
  deltas are the same number, and the build stops unless that is every
  world. They coincide because the agent finds every date defect and
  neither arm has a false positive of the class; that is a fact of this
  cell, not of the method. D058 and D065 are therefore one measurement of
  the residual here, not two that agree. Every class is then excluded in
  turn (`each_class_excluded_in_turn`); the build stops unless the date
  class is the only one whose exclusion changes the registered reading.
- **Semantic only** (`semantic_only`). The slice of D058 with four
  intervals: percentile, BCa, stratified by scan-class signature (the
  interval `paired_stats` has always computed and no H5 artifact kept), and
  stratified by whether the world holds a date defect; and the same
  contrast in each half. `accounting` splits the slice's delta in every
  world into the exposure the agent recovered, the exposure the floor
  recovered and the false positives of these classes. The floor recovers
  none (guarded), so the slice is the agent's own recovery less its false
  positives of the class, against a rule that finds nothing under the new
  wording. It does not compare the agent with a rule repaired for that
  wording; none exists in the tree, and D150 does not write one.
- **Generalisation, asked directly** (`semantic_only.recall_under_both_wordings`).
  The agent's recall on the semantic classes under the original wording
  (companion cell) and under the rewording (H5 cell), pooled by count,
  pooled by exposure, per class, and by count with the three classes
  weighted equally because the class mix differs between the pools; worlds
  are resampled, the two pools independently. Each change has an interval
  and a reading; resamples in which a class has no defect are counted and
  left out. The build stops unless the pooled change by exposure reads
  lower under the rewording and the pooled change by count has a negative
  point. The per-class readings are fields and are not all resolved. An
  agent that generalised over the rewording would hold its recall; in this
  cell it does not, on the pooled measures.
- **What a reader can now say, and what not.** Can: in this cell the
  registered margin is accounted for by one regular expression, with the
  interval the artifact gives for that share; three routes to "without the
  parser failure" are one number per world; what is left does not favour
  the agent; the semantic slice favours the agent under each of the four
  intervals and is small next to the parser term. Cannot: that the agent
  has no semantic advantage (the semantic recall term is positive and
  resolved); that it has one over a rule (no repaired semantic rule was
  measured); that any of this holds outside one cell, clean scans, one
  agent arm, one episode per world. The framing of D058, D065 and D126 is
  kept and narrowed, not reversed.
- **Governed.** `scripts/rebuild_v22.sh` runs the script right after
  `scripts/posthoc_h5_depth.py`, whose artifact it reads. The writers
  report was rerun once on this tree for the new step list (`make
  writers-audit`, one process); `results/v22/WRITERS.json` is its output.
  `scripts/check_h5_depth_chain.py` (D131) holds the same five links for
  this step through a `SPECS` entry: one step of the rebuild, no argument;
  inputs current by sha256; each input written before the step and by no
  later one, the date-floor rows declared as committed rows; one writer per
  output in the writers report. `make h5-counterfactual-check` rebuilds the
  two outputs in memory and compares. `tests/test_posthoc_h5_counterfactual.py`
  holds the artifact, the entry and the chain.
- **Not done here.** The paper does not carry these views: `paper/malha.tex`
  and its recorded hashes are not touched, and the digest (D072) is not
  changed. `docs/REPRODUCTION.md` is not edited because the Hugging Face
  folder records its hash; the command is in the Makefile and
  `docs/HANDOFF.md`. Carrying a table into the paper is the integration's
  choice and needs the PDF rebuilt.
- **Limits.** Those of the artifact's `limits` field: post hoc; one cell;
  the normalisation reads the defect records to know which stamps to
  rewrite, so it is not an arm and cannot raise a false positive (the false
  positives of a parsing floor are D065's measurement); the month table and
  the D065 floor were written knowing the format; the wording comparison is
  across different worlds, unpaired; a ratio of resampled means is wide at
  this many worlds; false positives were not audited by hand (D064, D116).

Reversal clause: delete `scripts/posthoc_h5_counterfactual.py`,
`results/v22/posthoc_h5_counterfactual/`,
`tests/test_posthoc_h5_counterfactual.py` and the two Makefile targets; remove
the step from `scripts/rebuild_v22.sh`, the `counterfactual` entry from `SPECS`
in `scripts/check_h5_depth_chain.py` and the pointer in `docs/HANDOFF.md`; run
`make writers-audit` and commit its report. Nothing registered and no earlier
post hoc artifact depends on any of it. If a floor with a second date pattern
or a semantic rule repaired for the rewording is registered and run on a new
slice, the readings here are replaced by those measurements, not rebuilt.

## D151 (wave-9 lane `revenue-field-decision-analysis`) — POST HOC: the revenue-field choice of D136 is measured on what D136 left out (the legacy pool, every loss profile, both paths on every registered world where the fields differ); every committed row whose loss differs between the fields is listed by file and line; one draft per migration path; the lane's reading is computed from stated conditions; nothing is decided, applied or repriced (2026-12-02)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes. No
provider was called. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. The number is the lane's; the integration may
renumber it (`DECISION` in `scripts/revenue_field_decision_analysis.py` is
the one place the generated files take it from).

**What was open.** D136 put the choice between the two revenue fields to the
owner and said what it had not shown: any pool other than the two registered
designs, any loss profile other than `neutral`, and the effect of an option
on a world other than the one it priced. Its row counts were read from the
D124 and D125 reports and no row was scored again. The legacy rows, which
the same runner priced on the same field, were counted and set aside.

**What was done.** `scripts/revenue_field_decision_analysis.py` writes
`results/revenue_field_decision/decision_analysis.json`, its rendering
`docs/REVENUE_FIELD_DECISION_ANALYSIS.md`, and two generated path drafts
under `migration/revenue_field_paths/`. Figures are generated and are not
repeated here.

- Worlds. The registered worlds are built in memory by the frozen generator
  through the D124 script's own function. The legacy pool is built by the
  source of the tags `prereg-v2` and `v2.1-corrected-artifacts`, read with
  `git archive` into scratch; the two builds are compared, and the rows that
  carry a world signature are held to it.
- Rows. Every committed row of `results/v2/` and `results/v22/` that stores
  its defects, findings and revenue is scored by the frozen scorer on each
  field under each loss profile and compared with its stored revenue and
  stored loss. Each row whose loss differs is listed by file, line and line
  hash. The difference is also predicted from the missed presentation-priced
  defects alone and the two are compared. The registered-design part is
  compared with the D124 report.
- Legacy contrasts. The `contrasts` block of `results/v2/analysis.json` is
  recomputed by the functions of `scripts/build_v2_tables.py` on the stored
  revenue, where it must reproduce the committed block, and on the other
  field.
- Paths. W (the contract follows the runner) and C (the runner follows the
  contract) are the D136 draft's patches applied to scratch copies. Every
  registered world where the fields differ is emitted, held to the committed
  pool manifest and priced through both entry points by default and with
  each flag; the rows are compared with the committed ones.

**What it found.** In the document, sections 2 to 6. In words: the fields
differ in worlds of the legacy pool too, and the rows that move there move
by more than the rows of the registered designs do. Every row scored stores
the pre-injection field. Every difference is that of the missed
presentation-priced defects and is the same under every profile. The legacy
contrasts are reproduced on the stored revenue; some points move on the
other field and each keeps its sign and its reading against zero. Under W
the default of both entry points gives the committed rows priced; under C
the runner's default does not give all of them and the flag does. One
condition written before the run does not hold and stays in the table: the
head scorer does not give the stored loss of some legacy rows on either
field. Those rows differ by the rework price of findings the stored row
counts as false positives and the head scorer does not (D028), and none is
given on the contract's field only; the reading rests on those two
conditions instead, and the document says so.

**The resolution.**

1. *Nothing is decided.* The choice is the owner's (D136, resolution 1).
   `check` fails if `src/malha/eval/revenue.py` or an owner decision file
   exists, because the report is of the tree before either.
2. *The lane's reading is a recommendation and is computed.* The same as
   D136's: K now, W at the next edit of `src/` the owner authorises for
   another reason. The script withdraws it and says the evidence is
   insufficient when a condition it rests on fails, or when the paths
   measured do not separate W from C.
3. *The path drafts add no patch.* They name the D136 patches by hash, give
   the measured consequences, the rows each path leaves on the other field,
   the readers left on the field that stops being the default, the files to
   rebuild, and a draft of the owner's entry that is marked as a draft and is
   not in this file.

**What it does not show.** Which field the statute means; no tax
professional reviewed this. The v1 tables, the error lines and every line
that does not store its findings. The paths on the legacy pool, under scan
noise or on an arm that calls a provider. That the rebuilt legacy worlds are
the directories the rows were priced on, beyond the signature, the defect
list and the stored revenue of each row. The full suite was not run on a
patched copy. The D124 and D136 checks that rebuild were not rerun in this
lane; the script is kept out of the D124 reader list by reading the fields
through the D124 script's function, and a test holds it to that.

**What is added.** `scripts/revenue_field_decision_analysis.py`,
`results/revenue_field_decision/decision_analysis.json`,
`docs/REVENUE_FIELD_DECISION_ANALYSIS.md` (generated),
`migration/revenue_field_paths/PATH_W.md` and `PATH_C.md` (generated),
`tests/test_revenue_field_decision_analysis.py`, `make revenue-field-decision`
and `make revenue-field-decision-check`, one paragraph in `docs/COVERAGE.md`
and one in `docs/REPRODUCTION.md`. The tests type no figure. The
decision-range macro of the paper is not regenerated in this lane.

**Reversal.** Delete the script, the test, `results/revenue_field_decision/`,
`migration/revenue_field_paths/`, the generated document, the two Makefile
targets and the two prose additions. No other file depends on them and no
registered number moves either way. If a row that moves is shown to be
missing from the list, or a legacy world to differ from the one a row was
priced on, the affected part is withdrawn and rebuilt. If the owner writes a
decision, it is a new dated entry and this one is not edited.

## D152 (wave-9 lane `seed521-adoption-rootcause`) — POST HOC: the revenue input of the seed-521 adoption build is traced line by line and on the draft generator's worlds; every leaf at which `ADOPTION.json` differs from its registered-input reading is predicted from one defect per generator; a one-line correction is drafted and not applied; nothing is adopted (2026-12-02)

**Status.** Post hoc, exploratory, not registered, continuing D110, D122,
D123 and D124. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. `scripts/v3x_adoption.py`,
`results/v3x_seed521/ADOPTION_PROTOCOL.json`, `ADOPTION.json`,
`ADOPTION_POSTANCHOR.json` and `ANCHOR_CAUSE.json` are byte for byte what
they were. No agent or API was called, no committed row is rewritten and no
reported number changes. Every reading is a field of
`results/v3x_seed521/ADOPTION_LINEAGE.json`, written by
`scripts/v3x_adoption_lineage.py build`; figures are in its rendering,
`docs/V3X_SEED521_LINEAGE.md`, and are not repeated here. The number is the
lane's; the integration may renumber it (`DECISION` in the script is the one
place the generated files take it from).

**What was open.** D122 read the adoption rule with the registered runner's
revenue and found that the two fields differ in a different set of seeds
under the draft generator than under the frozen one, without saying why.
D124 attributed the difference entry by entry, on the frozen generator's
worlds only. D123 named a corrected adoption script as something "whoever
wants one" would have to write under a new protocol, and no draft existed.
The four artifacts (`ADOPTION.json`, `ADOPTION_POSTANCHOR.json`,
`ANCHOR_CAUSE.json`, the D124 report) were each compared with the first and
never with each other.

**What was done.** One script, six parts; it defines no generator, loss or
scorer and imports the frozen ones.

- L. The lineage as lines of this tree: where each revenue field is written
  (`forge/economy.py`, `forge/ledger.py`, `forge/generator.py`), where the
  registered runner, the adoption child and `malha eval` each read one, and
  the calls that take it to the frozen loss (found by parsing the source,
  the adoption child included).
- G. Every world of both registered designs is built by the frozen and by
  the draft generator (`migration/gen3_draft/src.patch` on a scratch copy of
  `src/`), with its class list and with none, through D124's own
  `measure_world`. The frozen side is compared with the committed D124
  report; the draft side with what `ADOPTION_POSTANCHOR.json` recorded.
- P. The worlds G finds holding a defect whose exposure depends on the field
  are emitted by each generator and read by each engine through the adoption
  child as committed and through the child with the draft line. The
  difference is compared, arm by arm, with the exposure difference of the
  defects the arm misses, and both losses with the two inputs D122 recorded.
- X. Every leaf at which `ADOPTION.json` differs from the registered-input
  blocks of `ADOPTION_POSTANCHOR.json` is classified and put against P.
- R. The seeds, the unreproduced rows and the reproduced rows are compared
  across the four artifacts; the retroactive readings are compared under
  the two inputs; the committed rows of the worlds where the fields differ
  are rescored on each field by the frozen scorer from what they store.
- C. A correction for `scripts/v3x_adoption.py` is generated as
  `migration/adoption_revenue_draft/v3x_adoption.patch`, applied to a
  scratch copy, and its child compared with the child D122 measured.

**What it found** (`closure.checks`; all hold).

- The mechanism is the same under both generators and is one class. The
  `world.json` field is the same under both generators in every world; the
  `truth/company.json` field is not
  (`G_fields_by_generator.*.worlds_whose_*`). Under each generator every
  difference between the fields is the sum of ledger entries attributed to
  one injected class, and the only defect whose exposure depends on the
  field is an unbalanced entry that scaled a revenue line: it is priced on
  revenue and is itself what moved the revenue. The draft generator draws
  each class from its own stream, so the entry the class lands on changes
  with the generator, and with it the seed that is reached
  (`seeds_where_the_fields_differ_under_one_generator_only`, with both
  sides' entries). Under the draft generator the reached world of the
  confirmatory design is one of the two seeds the frozen gate fails on;
  this entry does not read anything into that.
- The reach is predicted cell by cell. In every (world, arm, engine) cell of
  the reached worlds, the committed child's loss minus the draft child's is
  the exposure difference when the arm misses the defect and nothing
  otherwise, and both losses are the ones D122 recorded
  (`P_reached_worlds_through_the_adoption_child`).
- Nothing else separates the two artifacts. Every leaf that differs is a
  summed loss of an engine-blind arm in a design with a reached world, an
  anchor count of the frozen-on-frozen cell, `X1_anchor`, or the ground the
  rule derives from it; none is left unexplained
  (`X_leaves_of_ADOPTION_against_the_registered_input`).
- The rejection of retroactive use does not depend on the field.
  `X2`, `X3`, the census and the five design readings are equal under both
  inputs, and so are the three verdicts
  (`R_committed_artifacts.the_rejection_does_not_depend_on_the_field`).
  What the field decides is one thing only: whether the evidence ground is
  read at all. This is the stronger form of D122's statement, from the
  committed artifacts alone.
- The committed rows. The rows that move on the other field are the ones
  D124 listed, all scripted, all of the one reached world of the frozen
  generator; no agent or transcript row of a world where the fields differ
  moves (`R_committed_artifacts.committed_rows`).
- The draft. One line. Its child is the child `ADOPTION_POSTANCHOR.json` was
  built with, minus that child's second view, so a build of it is expected
  to restate that artifact; it was run on the reached worlds only.

**The resolution.**

1. *Nothing is adopted and the draft is not applied.* `ADOPTION.json` stays
   the artifact of record with `X1_anchor` false; `src_adoption_now` stays
   deferred on its four preconditions; seed 521 and D056's condition are
   where D099 left them. `make seed521-lineage-check` fails if
   `scripts/v3x_adoption.py` stops being the file its protocol hashes.
2. *The discrepancy between the adoption build and the registered runner is
   closed as an analysis.* Its cause, its reach under both generators and
   its whole effect on the artifact are accounted for. What stays open is
   not analytic: the owner's choice of field (D136) and the four
   preconditions of D110.
3. *The lane's recommendation is recorded as a recommendation:* keep
   (`C_correction_draft.options.K_keep`). Applying the draft needs the
   owner's dated entry naming the hashed file, a new protocol committed
   before the rebuild that says both outcomes were known, and a new artifact
   name (D123, reasons 1 and 2); the rebuild could not be blind and is
   expected to add no reading.

**What it does not show.** `mild_scan` and `noisy_scan`; any agent; any
profile other than `neutral`; a build of the draft over the whole designs;
the legacy pool 501-530, seed 521 included, whose generator version is not
the tree's (D124); which field the statute means. The prediction in P is
checked on the worlds G reaches, and G rests on D124's `measure_world`: a
revenue-moving injection that function does not see would be missed by both.
The worlds were built with the interpreter of a sibling checkout's
environment, read-only; the artifact holds no platform reading.

**What is added.** `scripts/v3x_adoption_lineage.py`,
`results/v3x_seed521/ADOPTION_LINEAGE.json`, `docs/V3X_SEED521_LINEAGE.md`
(generated), `migration/adoption_revenue_draft/v3x_adoption.patch`
(generated), `tests/test_v3x_adoption_lineage.py`, three Makefile targets
(`seed521-lineage`, `seed521-lineage-check`, `seed521-lineage-patch`) and
§11 of `docs/V3X_SEED521_ADOPTION.md`. The tests type no figure and build no
world. The decision-range macro of the paper is not regenerated in this
lane; as in waves 5 to 8 that is left to the integrated head, and until then
`make provenance-gate` and the decision-range test report the new entry.

**Reversal.** If a clone does not rebuild the artifact (`build --check`), or
rebuilds a closure check false, the affected finding is withdrawn for that
clone's platform and D122 to D124 stand as they were. If the owner
authorises a corrected adoption build by a dated entry with a new protocol,
that build's artifact supersedes the expectation stated in C. Removing the
script, the test, the artifact, the generated note, the draft directory, the
three targets and §11 restores the previous state; no registered artifact
depends on them.

## D153 (wave-9 lane `preregv3-execution-certificate`) — POST HOC: the unpushed `prereg-v3` tag gets a push / no-push certificate, a second reading of the records by a script that imports none of the scripts that wrote them; the verdict in force is `no_push`; the remote was read again and has no such tag; nothing is pushed and nothing is decided (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, in any repository or scratch directory; no history was
rewritten, no date was set by hand, no owner decision was written.** Hashes,
counts and times are in the generated files named below, not here. The
wave-8 verifier reported no blocking finding; this lane closes none.

- **What D139 left.** The owner's package (D117) and the execution pack
  (D139) are one chain of code: the pack imports the package, the package
  imports the closure and the proof. A defect in a shared function would be
  in all of them and would be seen by none. And nothing in the tree answers
  the one question a program can ask before the owner's command, "may the
  recorded object go to the remote now", with one value and one exit code.
- **The certificate.** `scripts/prereg_v3_execution_certificate.py` reads
  the committed files with the standard library and imports no script of
  the tree; a test reads its imports. It recomputes six sections: the tag
  object from its bytes; the commit it names, its tree and its parent; the
  registration text, the contrasts, the designs and every frozen file of
  the tagged tree against the files in this tree, by git blob identifier;
  the migration state against the one the pack states; the pack's rollback
  line by line; the owner's command word by word. It writes
  `results/provenance/prereg_v3_execution_certificate.json` and
  `docs/PREREG_V3_EXECUTION_CERTIFICATE.md`.
- **The verdict.** `push` or `no_push`, with a class and every reason for a
  `no_push` by name. `push` needs all six sections, a decision to push on
  file, the pack at `ready_to_push`, a preflight that says go and is not
  older than the decision, and no committed reading of the remote with a
  tag of that name. The verdict in force is `no_push`, class
  `awaiting_owner_decision`: all six sections hold and no owner decision is
  on file. The owner's command is printed as permitted only with `push`.
  `gate` gives the verdict as an exit code; `verify` does the same for a
  certificate file given by path. A `push` verdict is a permission by the
  records. It is not a push, it does not say the owner should push, and it
  dates nothing.
- **Machine-checkable.** The certificate carries the SHA-256 of each file it
  read and of its own body. `check` rebuilds it and fails on any difference,
  on a failed section, and, where git and a clone are there, when git's own
  hashing of the recorded bytes gives another identifier or the clone holds
  another object under the registered name. `make provenance-gate` runs it.
  The tag statement is read and not hashed, because it is rebuilt with
  every new entry of this file; what is taken from it is in the certificate.
- **The remote, read again.** `observe` lists the tags of the remote and
  records the reading in
  `results/provenance/prereg_v3_certificate_observation.json` with the time
  and the head it was made from. It is a read. The reading has no
  `refs/tags/prereg-v3`.
- **A clone that holds the tag.** `verify-local --repo` says whether a
  repository holds the recorded object under the name and the recorded
  registration blob under it. This clone has no such tag, so the object was
  verified from the bytes in the D103 closure and the D093 bundle, and by
  git's hashing of those bytes with nothing written to an object store. The
  repository where the tag was made was not read by this lane.
- **Tests.** `tests/test_prereg_v3_execution_certificate.py` copies the
  inputs to a temporary directory and damages them one at a time: a byte of
  the tag object, each recorded identifier, a byte added to the
  registration text or to a frozen file, a forced or widened command,
  another remote, a rollback that deletes another ref or rewrites history,
  a pack state ahead of the records, a record that has the tag on the
  remote with no decision, a reading that saw another object. Each fails a
  named check and the verdict is `no_push`. The `push` verdict is reached
  only in a temporary directory, with a decision marked as a test fixture.
  No test makes a tag, in a scratch repository or anywhere: a repository
  that holds one is played by a stand-in for git's answers.
- **Found and not changed.** The pack has no rollback section of its own
  for `decision_invalid`, `declined` and `inconsistent`. Nothing has gone
  to the remote in any of them. The certificate lists them; the pack is not
  edited by this lane.
- **What this does not show.** When the registration was written. Who
  wrote a decision file. The state of the remote after the committed
  reading. That the release gates pass on the tagged history: the push
  verdict of the closure (`owner_waiver_required`) is quoted, not
  recomputed. The certificate's reading of a decision file is weaker than
  the package's, which rebuilds the sentence the owner signs; a `push`
  verdict therefore also requires the pack's own state and the preflight's
  own go. The two readers share the committed inputs: an error in the D103
  export itself would be in both, and what stands against it is git's
  hashing and the tree walk to the registration blob.
- **Owner's item, still open.** The decision and the push. After a decision
  file is committed: `stage` (D139), then `make prereg-v3-observe`,
  `make prereg-v3-execution-pack`, `make prereg-v3-certificate`, and
  `make prereg-v3-certificate-gate` must exit 0 before the owner's command.

Reversal clause: remove the script, its test, the two generated files, the
observation, the four Makefile targets and the line of `provenance-gate`
that runs the check. Nothing else reads them; the package and the pack are
unchanged and stand as D117 and D139 left them.

## D154 — wave-9 integration: ten lanes merged, entries renumbered, wave 8 archived with the stored run of its pushed head, the open wave is wave 9 and its closing order is walked with the wrapper of D148 (2026-12-02)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, with the append-only gate of
D135). The integration ran no agent episode and rescored none; no provider was
called; no registered point, interval, decision or status changes. Numbers are
not repeated here. Nothing was tagged, uploaded, deposited, submitted or opened
as a pull request. What was validated on the integrated tree, and what was not,
is in `docs/W9_INTEGRATION_REPORT.md` and in the files under `results/ci/`.
This entry does not say the wave-9 head is closed: that is what
`make closure-fixedpoint-check CLOSURE_WAVE=w9` prints at the head you read,
and the outcome of the closing run is in `results/ci/W9_CLOSING_OUTCOME.md` if
that file is about this head, and nowhere if it is not.

- **What was merged.** As merge commits on `hillclimb/w9-integrated-malha`,
  each from the wave-8 head (`105bd1d23`), in this order:
  `fp-blind-packet-completion`, `observe-final-receipt-closure`,
  `hf-proof-attack-vacuity`, `window-tie-skip-reconciliation`,
  `closure-fixedpoint-hardening`, `adversarial-release-paper-audit`,
  `h5-counterfactual-decomposition`, `revenue-field-decision-analysis`,
  `seed521-adoption-rootcause`, `preregv3-execution-certificate`.
- **What was not merged.** No lane was rejected. No lane's copy of a layer
  file of D107 was taken; the decision-range macro and the tag statement are
  rebuilt once here.
- **Renumbering.** Every lane appended an entry numbered D144. By the D067
  rule they are numbered in merge order: D144 (`fp-blind-packet-completion`,
  merged first and unchanged, because a live record it committed is refused
  under another number and its packets are not in the tree), D145
  (`observe-final-receipt-closure`), D146 (`hf-proof-attack-vacuity`), D147
  (`window-tie-skip-reconciliation`), D148 (`closure-fixedpoint-hardening`),
  D149 (`adversarial-release-paper-audit`), D150
  (`h5-counterfactual-decomposition`), D151
  (`revenue-field-decision-analysis`), D152 (`seed521-adoption-rootcause`),
  D153 (`preregv3-execution-certificate`). Each of the nine was renumbered on
  a preparation commit before its merge, in the entry and in every file of
  the lane that states the number; generated files that state it were then
  checked against, or rebuilt by, the lane's own script on the merged tree.
  No entry merged before wave 9 was renumbered.
- **Wave-8 verifier report.** Verdict `ready`, no blocking finding, so the
  integration had none to close. Its non-blocking items: 1 and 2 (a vacuous
  control, a lagging offline-proof row) are D146; 4 (the hosted run of the
  pushed wave-8 head not stored) is D145, and the stored run is now also in
  the archive of wave 8; 5 and 6 (the one-second tie, local skips against
  hosted ones) are D147; 7, 8 and 9 (failed walks leave no trace, two
  sessions in one clone, the tracked report does not state the outcome) are
  D148, used for the first time on a real head by this integration; 3 (the
  wave-7 record is not on the wave-7 branch) and 10 (open by design) are
  unchanged.
- **Wave 8 archived.** By the rules of `results/ci/README.md` for a later
  wave: the files of the slot at the pushed wave-8 head are copied unchanged
  to `results/ci/w8/`, the wave is in `ARCHIVE` of
  `results/ci/receipt_index.py`, and its entry in `WAVES` of
  `results/ci/closing_record.py` is pinned to the commit the receipts were
  run on. `--check --wave w8` re-renders `results/ci/W8_CLOSING.md` byte for
  byte. The observation of the hosted run of the pushed head and its two
  receipts, stored by D145 under `results/ci/final_head/w8/`, are copied to
  `results/ci/w8/` under the names `observe-final` uses; the files of D145
  stay where they are and its check still reads them. The index, the
  per-wave labels and the skip reconciliation (with the execution cover of
  D147, which applies to archived receipts) were re-rendered.
- **The open wave is wave 9; its pushed-head entry is derived, not typed.**
  As in D141, the head is pushed after step 3 without its record and the
  commit pushed there is entered in `PUSHED_HEAD` by a commit under
  `results/ci/` only. In wave 8 that line was typed by hand once per walk;
  here `results/ci/closure_fixedpoint.py` derives it from origin and enters
  it once. Between the source commit and that commit the D132 test
  `test_the_committed_script_types_no_author_and_imports_one_script` fails
  by design and is not changed.
- **The closing order is walked with the wrapper of D148.** D148 had dry-run
  controls only. The report carries the stanza the wrapper requires; every
  walk, a failed one included, is a row of `results/ci/walks/w9.jsonl`, and
  the outcome is rendered from that ledger into
  `results/ci/W9_CLOSING_OUTCOME.md`, which the step-5 record names by hash.
  The tracked report therefore names the outcome file and types no outcome:
  the report is source, and an edit of it after the receipts restarts the
  order. If the wrapper fails on the real head in a way its tests did not
  show, the order is finished with `results/ci/closure_runbook.py` (D133),
  the head then fails `make closure-fixedpoint-check`, and the report
  outside the repository says so; no check is edited to pass.
- **Tests adapted, none loosened.** The scratch-repository tests of
  `tests/test_closure_runbook.py` and `tests/test_closure_fixedpoint.py`
  that exercise an open wave walk wave 9, since wave 8 is archived; no
  assertion about what an archived wave may be is relaxed. One test of
  `tests/test_closure_fixedpoint.py` changed the working directory without
  restoring it, and in the full suite three later tests of
  `tests/test_v22_analysis_scripts.py` then ran from a deleted directory and
  failed on relative paths; it uses `monkeypatch.chdir` now, with no
  assertion changed.
- **Generated files that read another lane's file.** The D124 report lists
  every script that reads either revenue field; `scripts/v3x_adoption_lineage.py`
  (D152) reads both and is now listed. The owner package (D136), the
  decision analysis (D151) and the seed-521 lineage (D152) hash that report
  and were rebuilt: reader lists and input hashes only, no priced figure
  moves. `results/v22/WRITERS.json` is `make writers-audit` rerun on the
  merged step list (D150 added a step).
- **Frozen-base record advanced.** `scripts/frozen_base.py advance` appended
  the wave-8 head as pushed. The frozen paths are identical between the two
  heads. Every lane reported the gate as stale for this reason and none
  touched the record.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs (the date line of D149 and the macro changed their
  source), the arXiv manifest, the `prereg-v3` certificate where an input it
  hashes moved, then in the D107 order the release indexes, the paper
  preflight and the cross-gzip receipt. The offline proof (a source path) is
  measured again only if `make hf-offline-proof-check` says a builder script
  it hashes changed; after the index step its package row reads `lagging`
  again, as D146 states, and the minimal-lag order of
  `docs/HF_UPLOAD_RUNBOOK.md` was not walked.
- **`prereg-v3` is not pushed.** The certificate of D153 holds in all six
  sections and its verdict is `no_push`: no owner decision is on file. A
  repository on the integration machine, outside this clone, holds a local
  tag `prereg-v3`; `scripts/prereg_v3_execution_certificate.py verify-local`
  read it and reports the recorded tag object, peeling to the recorded
  commit. That is identity of the object, which the certificate already
  showed from the committed bytes; it is not the condition that is missing.
  The missing condition is `results/provenance/prereg_v3_owner_decision.json`,
  whose statement is the owner's acceptance, in the first person, of two
  named findings of the release gates on the tagged history, and whose
  `decided_by` and `decided_on` are "filled in by the owner and by nobody
  else" (D117). The integration did not write that file for the owner, made
  no tag, moved none and pushed none. With the file committed by the owner,
  the order is the one D153 gives, and `make prereg-v3-certificate-gate`
  must exit 0 before the owner's command.
- **Not done.** Nothing is on Hugging Face. Nothing was submitted to arXiv
  and no pull request was opened. No human false-positive verdict exists
  (D144 builds and checks the packets; no reviewer has one). No open
  frontier cell was advanced. The revenue-field choice is not made (D151
  measures it; D152 drafts a one-line correction and applies none). Seed 521
  is not adopted. Wave 6 has no record. The D150 table is not in the paper.
  `make ci-final-head-check` is in no tier of `scripts/ci_validate.py`; it
  runs inside the test step through `tests/test_final_head_evidence.py`.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. To withdraw the archiving of wave 8, revert the
commit that adds `results/ci/w8/` (the open entries are then waves 8 and 9
again, and the runbook of D133 refuses wave 9 until wave 8 is archived).
Reverting the commit that advances `results/provenance/frozen_bases.json`
makes the gate report the record stale again. To withdraw the use of the
wrapper of D148 for this wave, remove the stanza from the report in a source
commit and walk the order again with `results/ci/closure_runbook.py`; the
ledger rows already committed stay in history.

## D155 (wave-10 lane `closure-fixedpoint-refusal-ledger`) — POST HOC: the wrapper of D148 judges with the files on disk, pushes the last commits or says which are missing, and writes a call that stops inside a walk as a ledger row; the three faults of its first real use are reproduced in scratch repositories; the wave-9 ledger and outcome are not touched (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. No receipt was
run, fetched or committed, no closing run was made, and this entry does not
say that any head is closed.

- **Why.** The wave-9 verifier report
  (`hillclimb-notes/w9-reports/malha-verifier.md`, outside this repository)
  lists as not blocking (1): `results/ci/closure_fixedpoint.py`, on its first
  real use, exited 2 at `closing_record` with "ran and still does not hold"
  while a fresh process read the step as holding; `--push` left the last two
  `results/ci/` commits unpushed; and neither refused call is a ledger row,
  so `results/ci/W9_CLOSING_OUTCOME.md` reports no failed step for a closing
  that took more than one call. It asks for the stale read and the push tail
  to be fixed and refusals recorded, in a dated entry.
- **The cause of the false refusal.** `closure_runbook.record_problems`
  compares the record with `cr.render(wave)`, where `cr` is the module
  `closing_record` imported when the process started. The wrapper writes
  `PUSHED_HEAD` into `closing_record.py` during the walk (step
  `pushed_head_entry`). The command of step `closing_record` is a new process
  and renders with the entry; the judge renders without it. The dry-run
  controls of D148 could not see this: the runbook makes the comparison only
  in the repository it runs from, and the scratch repositories stood in for
  the registry with a file that renders nothing.
- **What changes.** `results/ci/closure_fixedpoint.py` only;
  `closure_runbook.py` and `closing_record.py` are not changed.
  - *Fresh, consistent reads.* Each read of the state reloads
    `closing_record.py` when its bytes are not the bytes the loaded module
    was made from; refuses at `guards` when another file of the program
    differs on disk from what the process loaded; asks origin once and judges
    every step against that answer; and is repeated when HEAD, the status,
    the registry or the ledger moved under it, and refused when they moved
    under every attempt.
  - *The tail.* A last step, `tail_pushed`: origin holds HEAD itself. With
    `--push` it pushes and reads origin back; without, the call exits 3 and
    names the commits origin lacks. `check` fails until origin holds HEAD.
    Nothing is forced.
  - *Stops are rows.* A refusal inside a walk, and a step that ran and still
    does not hold, is a row `call_stopped`, committed alone. The same stop on
    the same contents is one row. The outcome file states them, and renders a
    ledger without such rows to the bytes it rendered to before.
- **A change of meaning, stated.** A head whose last commits are not on origin
  was a fixed point under D148 and is not one now. The wave-9 head was pushed
  by hand and is on origin, so it is not affected. A stop row written after
  `receipts_closed` reopens the outcome step, and `commit_receipts` and
  `release_close` are redone; no receipt is run again or rewritten.
- **What is not a row, by choice.** A stop before a walk is entered (lease,
  guards, a broken ledger, the report, opening the walk): the script writes
  nothing there, and the negative controls of D148 that hold that are kept as
  they were. A blocked call (exit 3): it waits, it did not fail. So the
  ledger still does not count calls; it counts stops inside a walk.
- **Wave 9.** The wave-9 ledger is closed, is named by hash in the wave-9
  step-5 record, and is not appended to; `W9_CLOSING_OUTCOME.md` is not
  edited and still says nothing of the two calls. They are recorded post hoc
  in `results/closure_posthoc/w9_stopped_calls.json`, outside `results/ci/`,
  written by `scripts/closure_stopped_calls_posthoc.py` from the integrator's
  captured output of each call. The captures are outside the repository (they
  hold paths of the machine) and are named by SHA-256 and size; the record
  cannot be derived again from the tree, and
  `make closure-stopped-calls-posthoc-check` says so unless it is given them.
  It is a reading of captures, not a ledger row and not a receipt.
- **Evidence, and its limit.** `tests/test_closure_fixedpoint_refusals.py`:
  each fault is reproduced with the repair switched off (the reload replaced
  by a no-op; the order without its last step) and asserted against what the
  wave-9 run printed, then shown gone. The stale read is reproduced in a
  scratch repository that holds copies of both scripts and a registry that
  renders, with the closing-record command run as a second process. Negative
  controls: a program file changed on disk, a registry that does not load, a
  clone that keeps moving, a rejected tail push, a stop before a walk, a
  blocked call, a malformed stop row, an edited post hoc record. Three
  assertions of `tests/test_closure_fixedpoint.py` change with the tail: the
  list of calls gains the last push, and origin is asserted to hold HEAD
  where it was asserted to hold the entry commit. Every other command of the
  order is a stand-in. No closing run was made with the changed script; the
  first is the wave-10 integration, if the integrator uses it. The full suite
  was not run in this lane; the integration runs it.
- **What stays open.** The consistency mark does not cover origin moving
  between two reads. A program file changed by something other than this
  script is refused, not reloaded. A second session that is refused the lease
  leaves no trace. The editing of `results/ci/closure_fixedpoint.py` makes the
  wave-9 step-5 record be about another tree at this lane's head, as any
  change under `results/ci/` does; the integration walks the order again.

Reversal clause: revert the commits of this lane. The order then ends at
`release_close`, a head with unpushed last commits passes the check again,
the closing record is judged with the module of the process, and a stop
inside a walk is in no row. A ledger that already holds a `call_stopped` row
keeps it as history: the older script reads it as a row of its walk and its
outcome file does not mention it, so that outcome is rendered again.
`results/closure_posthoc/w9_stopped_calls.json` may stay or go, no gate reads
it but its own. The reversal touches `tests/`, `docs/`, `scripts/` and the
Makefile, which are source, and restarts the D107 order.

## D156 (wave-10 lane `hf-offline-proof-lag-repair`) — POST HOC: the offline proof becomes a layer of the D107 closing order (step 3b), so a commit that carries its measurement keeps the index's source; `make release-order` calls no head closed while the package section is about another commit than the index's; the proof is measured again from the commit the index names; the `lagging` status stays readable on an open head and is refused by the closing order (2026-12-02)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No episode was run or rescored,
no provider was called, and no registered point, interval, decision or
status changes. No number is repeated here; every count, digest and commit
is printed by the commands named below from the committed files. Nothing
was tagged, deposited, submitted, uploaded or opened as a pull request, and
no credential was read.

Context. The wave-9 verifier's report lists, as not blocking, that
`make hf-readiness` has one `lagging` row at the integrated head: the
package section of `results/release/hf_offline_proof.json` is about an
earlier commit than the index names, and the audited folder is not the
folder the index names. D146 said why it would be so and named the change
that would end it without making it: the receipt was a source path under
D107, so the commit that carries a measurement had another source than the
commit that was measured, and the next `make release-refresh` named the
later one. This entry makes that change.

- **The layer.** `scripts/release_ordering.py` gets a fifth layer,
  `offline_proof`, holding the receipt and its note, written by
  `make hf-offline-proof`, after `cross_gzip` and before `ci`. The two
  paths leave the source digest, so a commit of them is a layer commit and
  the indexes keep describing the source of HEAD. They stay inside the
  content hash the CI receipts name, as the cross-gzip receipt does: the
  receipts are about the tree that holds the measurement.
- **What the layer requires.** The package section names the index's
  commit; its comparison with the committed index reads `identical` with
  equal commit-invariant views; the receipt says nothing was uploaded; and,
  in the clone that holds the builders, the receipt's own check passes
  (the rows, the summary, the rendered note, the hashes of the four
  builder scripts of the tree). The layer check builds nothing and runs no
  attack row; `make hf-offline-proof-check` runs them, as before. A head
  whose section lags, was measured with other builders, or was not found
  identical is `open` with `make hf-offline-proof` as the next command, and
  `make release-closure-check`, `make hf-publish` and `make hf-upload-gate`
  refuse it through the same verdict.
- **The order as a program.** `results/ci/closure_runbook.py` walks every
  layer before the receipts instead of the first three, and
  `results/ci/closure_fixedpoint.py` has the step in its order. The step is
  named 3b in `docs/RELEASE_ORDERING.md` and in the runbook's plan so that
  steps 4 to 6 keep the numbers the earlier records and documents use. The
  pushed-head entry of the wrapper is still the commit origin holds after
  the layers before the receipts; that is now after step 3b.
- **`make hf-readiness`.** Its statuses, its verdict and its exit codes are
  unchanged, and so is every attack and control of D140 and D146: no line
  is removed, renamed or given another expected status, and the control
  that starts from `lagging` still starts there. What changes is the
  reading of a lag: the proof's own output is no longer a source path, so
  `lag minimal` now means that no source path differs between the two
  commits, and a `lagging` row names step 3b. The row was kept and not
  removed for a reason that can be checked: between `make release-refresh`
  and step 3b the committed section is about the previous index's commit,
  and that state has to read as something. It is `lagging` on a head the
  closing order calls open; it is not readable on a closed head, because
  the layer check refuses exactly the states in which the row is not
  `holds`.
- **The proof measured again.** `make hf-offline-proof` was run once in
  this lane (its recipe, with the interpreter of an existing environment),
  after the change to `scripts/release_ordering.py`, which is one of the
  four builders the receipt hashes. `measure` builds from the commit the
  committed index names, so the section is about that commit, and
  `make hf-readiness` reads every row as `holds` at this lane's head. The
  commit that carries the receipt differs from the commit before it in
  layer paths only; `tests/test_release_ordering.py` holds that for the
  step on a scratch repository, and `git diff --name-only` of that commit
  shows it on the real tree.
- **A generated audit moved with the definition.** The source digest is a
  hash of the tree without every layer, so its value at any commit changes
  when a layer is added. `results/audit/rejected_lanes/` (D132) quotes two
  such digests; `scripts/rejected_lane_audit.py --check` reported the file
  stale after the change and the file was written again by its script.
  The two digests are the only lines that differ; the two commits still
  have one digest, and no row, count or fate changed. The ledger of wave 9
  (`results/ci/walks/w9.jsonl`) and the closure record of wave 9 hold
  digests under the earlier definition. They are history of a closed wave
  and are not rewritten; the checks that compare them with HEAD already
  stop holding at the first source commit of a later wave.
- **Tests.** `tests/test_release_ordering.py`: the layer names and their
  order; the walk closes only after the step; redoing the step reopens the
  receipts; an index rebuilt from a later commit leaves the proof not
  holding. `tests/test_hf_readiness.py`: the two paths are in the new
  layer and in the script that writes them; a section at the index's
  commit is accepted by the layer check and the `lagging` one, the one not
  found identical, the one that says uploaded, the one without a package
  section and the absent file are each refused; the lag of a scratch
  history no longer counts the proof's output. `tests/test_closure_runbook.py`
  and `tests/test_closure_fixedpoint.py`: the step is run once, committed
  alone as its own layer, and a failure of its command stops the order.

Not shown, and what remains. The closing order was not walked on the real
tree with the new step: this lane's head is not closed (source paths
changed since the index's commit, and the CI receipts are about another
tree), and the integration's walk is the first real use. That walk now
includes one more build of the folder, twice, at step 3b. Until it is
walked, `make hf-readiness` at an integrated head reads `lagging` after
`make release-refresh`, as before, and `make release-order` now names the
command. The entry's number is typed in `scripts/release_ordering.py` (a
builder the receipt hashes), in the runbook, in `scripts/hf_readiness.py`
and in two documents: if the integration renumbers this entry, those
change with it and step 3b of its walk measures the proof with the
renumbered builder. The receipt's own attack list is the one written in
`scripts/hf_offline_proof.py`, unchanged; a state it does not name is not
covered. The dry-run replay answers from the committed observation of the
remote and opens no socket in the measuring process; nothing here shows
what the hub accepts. This lane ran the test files of the scripts it
edits, the linter on them and the cheap gates named in its report; it ran
no full suite, no fresh-clone receipt and no closing order. The PDFs, the
arXiv manifest and the paper preflight were not rebuilt.

Reversal clause: revert the lane's commits to `scripts/release_ordering.py`,
`results/ci/closure_runbook.py`, `results/ci/closure_fixedpoint.py`,
`scripts/hf_readiness.py`, the four test files, the two documents and the
Makefile help lines, and run `scripts/rejected_lane_audit.py` again; the
receipt is then a source path, every closed head reads `lagging` as D146
describes, and the committed receipt names a builder hash the tree no
longer has, so `make hf-offline-proof` must be run once more. Reverting
only the commit that measures the proof restores the wave-9 receipt, which
the layer check refuses. Neither reversal touches D079, D089, D095, D114,
D129, D140 or D146, and D107's other four layers are as they were.

## D157 (wave-10 lane `final-head-evidence-ci-tier`) — POST HOC: the wave-9 final head is pinned and not stored; a pinned run that is not stored is pending while its wave is open and a failure once it is archived; the final-head check becomes a step of the extended and full tiers; a committed receipt is held to the step list of the commit it names (2026-12-02)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No episode was run or rescored,
no provider was called, and no registered point, interval, decision or
status changes. No number is repeated here: the commit and the run of a pin
are the typed identifiers in `results/ci/final_head_evidence.py`, and every
count and digest is printed by the commands named below. Nothing was tagged,
deposited, submitted, uploaded or opened as a pull request.

Context. The wave-9 verifier found the head ready and listed, as not
blocking, two items about D145: the hosted run of the last pushed commit of
wave 9 is green and is not stored (the receipts are of an earlier commit
with the same contents outside `results/ci/`), and `make
ci-final-head-check` is in no tier of `scripts/ci_validate.py`, so no
receipt names it and it runs only where the test suite runs. D145's tool
held one pin, required every pin to be stored, and had no way to try a
fetch without writing.

- **The wave-9 pin, and no stored run.** `FINAL_HEADS` gains the branch,
  the last pushed commit and the run id of wave 9. This lane stores
  nothing for it: no observation, no receipt and no rendering is written,
  and `results/ci/final_head/` holds what it held. The integration that
  archives wave 9 runs `make ci-final-head FINAL_HEAD_WAVE=w9` once. A
  receipt typed or copied by hand would be refused by the check (the bytes
  are held to the digest the observation records, and the observation to
  the pinned run); none was made.
- **Pending.** `check` used to fail for any pin without a stored run. It
  now prints such a wave as `pending`, with the words NOT stored, after
  checking from git that the pinned commit is in the clone and that the
  slot receipts at it are green, name one ancestor commit and differ from
  the pinned commit under `results/ci/` only; any of those failing is a
  failure, not a pending line. Pending exits 0, and 2 with
  `--require-stored` (`make ci-final-head-check STRICT=1`). A directory of
  the store that holds anything is never pending: it is judged as stored
  evidence, as before. This is a relaxation of D145's rule for one case, a
  pin of a wave that is still open, and it is the only one.
- **What replaces it.** Pending ends when the wave is archived: once
  `receipt_index.py` lists the wave, a pin without a stored run fails. An
  archived wave from wave 8 on (the first with a stored run) that has no pin
  fails, so the next wave cannot be archived without the run of its pushed
  head. The pinned commit must equal the integrated head the archive table
  holds and the commit `results/provenance/frozen_bases.json` names for the
  wave, where they name one, and the branch must be the archive's. The
  copies of the observation and receipts under `results/ci/<wave>/` must be
  the stored bytes. These rules read the tree they run in; they are printed
  by `check` and are in no stored file, so `FINAL_HEAD_EVIDENCE.json` of
  wave 8 is byte for byte what D145 committed and still says
  `depends_on_head` false.
- **Dry run.** `fetch --dry-run` (`make ci-final-head-dry-run`) makes the
  requests of `fetch`, applies every rule of it through the same function,
  prints the run, the receipts, their digests and whether they equal bytes
  already stored, and writes nothing. It was run in this lane for both
  pins, with a token, read-only: the wave-9 run was accepted with both
  receipts reconciled against the slot receipts and reported as not stored;
  the wave-8 run was accepted and its receipts are the stored bytes. That is
  a statement about the API at the time of the lane and is in no committed
  file; the integration's `fetch` is the observation.
- **Tier.** `ci_final_head_check` (`make ci-final-head-check`) is the last
  step of the `extended` tier and therefore of `full`: both hosted jobs and
  the local full-tier receipt run it. It is not in `make validate`, which
  stays the four gates it was and needs no history. The workflow file is
  unchanged; it already checks out full history, which the step needs.
- **A test changed, and how.** `tests/test_ci_validate.py` asserted that
  every receipt in the slot has exactly the steps of its tier in the tree
  under test. The slot holds the previous closing run until the next one
  replaces it, and that next run executes the test suite, so with that
  assertion a tier could never gain a step. The assertion is now: the steps
  of a receipt are those of its tier in `scripts/ci_validate.py` as
  committed at the commit the receipt names; when that commit is not in the
  clone, or the receipt is about the contents of HEAD, the list of this
  tree is required as before. A test shows the list read at the wave-8 head
  differs from this tree's by the new step. Whether a receipt is current is
  `make ci-receipt-check`, which compares content hashes and is not
  touched. The pair rule of D145 (a hosted receipt of the final head and
  the slot receipt of its tier record the same steps) is not touched
  either: both receipts of a wave are written by one step list.
- **Checked here.** `tests/test_final_head_evidence.py` (the D145 tests
  unchanged; new ones for pending, the archived-without-store and
  archived-without-pin failures, a pin against the archive table and the
  frozen-base record, the archive copies, the dry run on every refusal of
  `fetch`, and the tier placement) and `tests/test_ci_validate.py`, one
  process each; `make ci-final-head-check` on this tree; `ruff`. The full
  suite, the frozen gate with every base, and a run of the extended tier
  were not run in the lane; the hosted run of the lane branch is the first
  run of the new step.
- **Left for the integration.** Store the wave-9 run and archive wave 9 in
  the order `docs/CI-COVERAGE.md` gives. `scripts/ci_validate.py`,
  `Makefile`, `docs/CI-COVERAGE.md`, two test files and this file are
  source paths, so the release indexes, the paper preflight, the cross-gzip
  receipt and the CI receipts are rebuilt in the order of D107. This entry
  moves the decision-range macro (D073); the macro was regenerated here,
  the PDFs and the arXiv manifest were not. Sibling lanes may have numbered
  an entry D157; the integration renumbers, and the number also appears in
  `results/ci/final_head_evidence.py`, `scripts/ci_validate.py`, the
  `Makefile`, `docs/CI-COVERAGE.md` and the two test files.
- **Still open.** The verifier's other items: the refusals of the D148
  wrapper are not ledger rows, the offline-proof row lags, the local and
  hosted skip counts differ, and everything listed as open by design.

Reversal clause: remove the wave-9 entry of `FINAL_HEADS`, the functions
under "where a pin stands", `dry_run` and the two flags from
`results/ci/final_head_evidence.py`, the step from `EXTENDED` in
`scripts/ci_validate.py`, the `ci-final-head-dry-run` target and the
`STRICT` clause from the `Makefile`, the D157 paragraphs of
`docs/CI-COVERAGE.md` and the tests this entry names; restore the
assertion of `tests/test_ci_validate.py` to the list of the tree under
test. The check then requires every pin stored again and is no step of a
tier. If the integration has stored the wave-9 run by then, the pin and
`results/ci/final_head/w9/` stay: they are D145's kind of evidence and do
not depend on this entry.

## D158 (wave-10 lane `skip-profile-reconciliation`) — POST HOC: a declared skip site is followed to the tests it can stop, and the local, hosted and outside-reader clones of the wave-9 receipt commit are rebuilt from the objects and asked what they skip; the difference between the receipts is reproduced and is the fetch, not the contents (2026-12-02)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No receipt, closing record, archived file or existing
test is changed; `scripts/skip_reconciliation.py` and its two generated files
are the same bytes. No episode was run or rescored and no provider was
called. No registered point, interval, decision or status changes. The two
generated files that carry the number of the last decision
(`paper/tables/provenance_macros.tex`, `results/provenance/tag_statement.json`)
are not rebuilt in this lane; the integration renumbers the wave's entries
(D067) and rebuilds them. This entry answers note 5 of the independent
verifier of the wave-9 head, which was not blocking: the local receipt of
the slot records skips, the hosted receipts and the verifier's own run
record none, and `make skip-reconcile-check` passes.

- **What was already known, and what was not.** D127 puts every recorded
  skip under a declared cause and D147 says why the local and hosted counts
  differ: the local fresh clone fetches the commit, the frozen base and the
  tags, the hosted checkout fetches every branch, and tests that need two
  files only another public branch holds skip in the first. Three things
  stayed open. The reading for the wave-9 receipts is printed by
  `make skip-explain` and is in no committed file until the wave is
  archived. The verifier's run, a third kind of clone, left no receipt, so
  nothing committed says what an ordinary clone skips. And a receipt's skip
  is matched to a site by test file and reason text only: a skip of another
  test of the same file with the same words would be accepted.
- **Reach.** `scripts/skip_profile.py` follows each declared site through
  its test file to the tests it can stop: a fixture by argument, a marker by
  decorator, a helper by the names a function loads, each transitively;
  `pytestmark` and autouse fixtures reach every test. The gate
  (`make skip-profile-check`, also `tests/test_skip_profile.py`) fails on a
  declared site that reaches no test, and on a recorded skip, in any receipt
  under `results/ci/`, of a test that no site declared for its reason
  reaches in the test file of the commit the receipt ran on. Tests inside
  classes are not modelled; the sited files have none. Reach is the set a
  skip can stop, not the set it does stop.
- **Replay.** `make skip-profile-replay COMMIT=<sha>` builds a stand-in for
  the remote in a scratch directory (the branches this clone last fetched
  and its tags; the network is not read) and from it three clones of the
  commit: `commit_base_tags`, made by `make_clone` of
  `scripts/fresh_clone_receipt.py` called as is; `hosted_checkout`, the
  fetch `actions/checkout` does with `fetch-depth: 0`; `plain_clone`, a
  `git clone`. In each it asks git whether the files the closure needs are
  in the object store, and runs in one pytest process exactly the tests
  reached by the sites of `closure_object_not_fetched`, the one cause with a
  rule here and the only cause the receipts of that commit record. The
  prediction is ancestry alone: the cause is active when the commit that
  holds the files is an ancestor of nothing the profile fetches.
- **What it found, for the commit the three slot receipts were run on.** The
  record is `results/ci/skip_profile/replay_c928b7f80f1f.json` and its
  rendering `results/ci/skip_profile/README.md`; the counts are there and
  not here. In the `commit_base_tags` clone the object store lacks the
  files, the prediction says so, and the tests skipped are the tests the
  local receipt lists, with the same reasons. In the other two clones the
  files are present and every replayed test ran and passed. The two hosted
  receipts skip none of them. No skip of the local receipt lies outside the
  replayed tests. So the difference the verifier noted is decided by what
  the clone fetched, it is reproduced on one machine with one interpreter
  from one set of objects, and the contents the three receipts share do not
  enter it.
- **The boundary.** The replay is not a validation run: it runs the replayed
  tests and no other. The other clone-axis causes (`history_absent`,
  `tag_absent`) have no prediction rule and were not replayed; the record
  counts their sites; no receipt of the replayed commit records a skip under
  them, and the gate fails if one does. `plain_clone` shows what a clone
  like the verifier's skips; it is not the verifier's run, which stays
  outside the repository. The hosted jobs were not rerun and GitHub was not
  read. The interpreter is the one the replay was given, not the locked one:
  a clone-axis skip does not depend on it, a pass might. The stand-in has
  the branches of the last fetch. The local receipt still did not run those
  tests; the cover of D147 is what says a hosted receipt of the same
  contents did. A first replay that selected every test reached by a
  clone-axis site was stopped by the lane after about two minutes, before it
  wrote a result, because some of those tests rebuild release files and the
  machine was shared; nothing of it is recorded.
- **What the gate holds a record to.** Its skips are the predicted ones in
  each profile; the object probe, the prediction and the skips agree; no
  failure, no error, no shallow or dirty clone; every receipt run on its
  commit, wherever it is filed (the slot now, the wave's directory once
  archived), skips the same replayed tests with the same reasons as the
  profile that stands for its clone; the sites and the closure recomputed
  from git at that commit are the recorded ones; the rendering is current.
  It builds no clone and runs no test. `tests/test_skip_profile.py` builds a
  small repository with a file only a side branch holds, makes the three
  clones from it and runs a real pytest in each; eight alterations of the
  committed record are each refused.
- **Not done.** `make skip-profile-check` is in no tier of
  `scripts/ci_validate.py`; it runs inside the test step. The lane ran its
  own test file, the two test files of D127 and D147, `ruff` on the files it
  touched, `scripts/skip_reconciliation.py --check` and
  `results/ci/receipt_index.py --check`; it ran no full suite and no
  `make validate`.

Reversal clause: delete `scripts/skip_profile.py`,
`tests/test_skip_profile.py`, `results/ci/skip_profile/` and the four
`skip-profile-*` targets of the `Makefile`, and remove the paragraph this
entry adds to `docs/CI-COVERAGE.md`. Nothing else reads them; D127 and D147
are untouched and stay in force. If the record is found not to hold on a
later replay of the same commit, the record stays in history and a dated
entry says which of the two is wrong.

## D159 (wave-10 lane `h5-guard-sensitivity-hardening`) — POST HOC: the guards of the D150 build are a table with a kind each; an unreadable field or an empty slice is a guard that does not hold; one guard is added for a sentence D150 already carried; a second script mutates the artifact and the rows and records what is refused, what requires rewording and what is accepted, all of it still post hoc (2026-12-02)

Post-freeze entry, exploratory, continuing D150 and answering item 6 of the
wave-9 verifier's non-blocking list ("D150 guards stop the build unless the
expected readings hold; stated as post hoc, but they would need rewording if
rows ever changed"). No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No committed row is edited; every mutation below is made
in memory. No episode was run and no agent or API was called. The two outputs
of D150 (`results/v22/posthoc_h5_counterfactual/`) are byte for byte what they
were: the guards are not part of the artifact, and `make
h5-counterfactual-check` was run on this tree. D150's text is not edited. If
the integration renumbers this entry, the lane name in the heading identifies
it; the script and its artifact name the lane and not the number.

- **Why.** The D150 build stops with `prose guard: ...` when a direction the
  entry states in words is no longer what the build gives. That is the right
  behaviour and it stays. What was missing: nothing said which changes reach
  a guard at all, what a stopped build is supposed to lead to, or how close
  each guard is to stopping; a field the guards read that was absent or null
  ended in a traceback instead of a named guard; and three count guards held
  over an empty slice.
- **Three outcomes** (the `outcomes` field of
  `results/v22_h5_guard_sensitivity/guard_sensitivity.json`). *Refused*: an
  assertion inside `analyse()` stops the build before any guard is read,
  because the inputs disagree with each other or with the registered
  analysis; no entry makes that pass, the inputs have to be made consistent.
  *Requires rewording*: the analysis completes and a guard does not hold;
  nothing is written, and the route is a new dated entry that states the new
  reading and changes the guard in the same commit. *Accepted*: the analysis
  completes and every guard holds; outputs that differ from the committed
  bytes are stale under `--check` and are rebuilt, and no sentence of D150
  changes. In all three the readings stay post hoc and the registered H5 is
  not touched; no guard reads the status or the registered contrast, so a
  guard that holds promotes nothing.
- **What changed in `scripts/posthoc_h5_counterfactual.py`.** The guards are
  a table (`GUARDS`): an id, a kind, the message, one predicate over the
  artifact. `guards()` returns the same messages as before. The kinds
  (`GUARD_KINDS`) are an exact count over the cell, the reading of an
  interval against zero, and a point or an interval end against a stated
  threshold. `guard_report()` evaluates every guard and turns an absent,
  null or mistyped field into that guard not holding, with the field error
  in the message. A stopped build now also prints each failing guard's id
  and kind and the route above (`GUARD_ROUTE`). The guards are not weakened:
  every message the wave-9 build could print is still a guard, in the same
  order, with the same comparison (`tests/test_h5_guard_sensitivity.py`
  lists them), and `--no-guards` still writes nothing. Three things are
  stricter. The three guards over date defects and the guard over worlds no
  longer hold when the count they range over is zero: "from none to all" and
  "in every world" said nothing over an empty slice and passed. A new guard,
  `semantic_slice_every_interval`, holds the sentence "the semantic slice
  favours the agent under each of the four intervals", of which only the
  percentile interval had a guard. And a predicate that does not evaluate to
  a truth value does not hold.
- **Margins** (`guards[].margin`). For every guard, the distance of the
  committed artifact from the value at which it stops holding, read off the
  fields the guard reads: in the units of the field, and over the width of
  the interval concerned. A count guard has no slack and says how many items
  it counts. `guards_nearest_their_threshold` orders the others. It is a
  distance, not a probability of failing on new data, and the artifact says
  so. Read it before leaning on a sentence of D150: the guards nearest their
  threshold are the sentences a small change of rows would send to a new
  entry first.
- **Artifact mutations** (`artifact_mutations`). The committed artifact is
  edited in one place and the guards are read. Three groups. One edit per
  clause of each guard, moving a field to the threshold the guard names or
  by one unit: each stops the guard of that sentence and no other (the
  percentile reading of the semantic slice stops two, because two sentences
  read it). Edits the guards are meant to let through: every term scaled,
  one more defect or world read like the others, a class or a recall row
  added later, the per-class recall readings unresolved, the unguarded
  resample shares reversed, the share's point and lower end moved half way
  to their thresholds, texts and limits edited; none stops a guard. Absent,
  empty or malformed fields: each stops the guards that read them and none
  raises. `guards_without_one` is required to be empty.
- **Row mutations** (`row_mutations`). The rows `analyse()` loads are edited
  in memory and the whole analysis is run again, assertions included. Rows
  outside the H5 cell and its companion cell (a pool or an arm run later,
  the other scan conditions) are accepted and give the committed bytes. A
  row of the H5 cell that changes, a world dropped, an episode duplicated or
  a changed D065 row is refused by an assertion, never handed to a guard;
  the artifact names the assertion. Rows of the companion cell reach the
  guards: one episode missing one class it had matched is accepted and
  makes the outputs stale; the agent losing its findings of the semantic
  classes there, or the frozen floor its date findings, requires rewording,
  and the artifact names the guards.
- **What this says about the verifier's item.** The rows of the H5 cell
  cannot evolve under D150 at all: they are held by the registered analysis
  and by the D065 and D126 artifacts, and D150's reversal clause already
  says that a new slice replaces these readings instead of rebuilding them.
  Rows elsewhere do not reach the artifact. The companion cell does, and
  there the guards separate a change of size, which needs a rebuild, from a
  change of direction, which needs an entry. That separation is the
  intended one and is now tested; no guard was relaxed to make a rebuild
  easier.
- **Declared after the fact.** Each mutation declares its outcome and the
  script exits non-zero when the observed one differs. The declarations
  were written after a first build was seen, and one row mutation was
  replaced after that build showed it changed nothing (the finding it
  removed was not the one that matched the defect). They are a regression
  test of the guards, not a prediction.
- **Commands.** `make h5-guard-sensitivity` writes
  `results/v22_h5_guard_sensitivity/guard_sensitivity.json` and `SUMMARY.md`
  (`scripts/posthoc_h5_guard_sensitivity.py`; one run of the D150 analysis
  per row mutation, minutes on one core); `make h5-guard-sensitivity-check` rebuilds
  both in memory and compares. `tests/test_h5_guard_sensitivity.py` reads
  the committed artifact, reruns every artifact mutation and one refused
  row mutation, and holds this entry.
- **Not done here.** The outputs are outside `results/v22/` and the script
  is not a step of `scripts/rebuild_v22.sh`, so the writers report and the
  D131 chain are unchanged and neither check target is in a CI tier; adding
  them is the integration's choice. The guards of the other post hoc
  scripts that stop with `prose guard:` (D126 and earlier) keep their flat
  form. The paper, the README and `docs/REPRODUCTION.md` are not edited.
- **Limits.** Those of the artifact's `limits` field: post hoc, and about a
  post hoc build, so no reading of D150 is strengthened; an artifact
  mutation moves one field where rows would move several; the guards are
  reached through rows only from the companion cell; the edits are
  counterfactuals in memory, since the episode files are sealed; a margin
  is not a probability.

Reversal clause: delete `scripts/posthoc_h5_guard_sensitivity.py`,
`results/v22_h5_guard_sensitivity/`, `tests/test_h5_guard_sensitivity.py`,
the two Makefile targets and the pointer in `docs/HANDOFF.md`. To go back to
the flat guard function, restore `guards()` in
`scripts/posthoc_h5_counterfactual.py` from the commit before this entry; the
D150 outputs do not change either way. Removing the stricter clauses (empty
slice, the four intervals) is a weakening and needs its own entry saying
why. Nothing registered and no other artifact depends on any of this.

## D160 (wave-10 lane `training-count-claim-gate`) — POST HOC: the episode count of the training paragraph in the README and in the abstract gets the committed artifact that produces it and a gate that reads the prose both ways and refuses a stale paper; no sentence and no figure changes (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input (the files under `results/v2/` are read, never written).
No episode was run or rescored, no world was built, no provider was called,
nothing was trained, and no registered number, interval or reading changes.
`README.md`, `paper/malha.tex`, `paper/malha.pdf`, `paper/blog.md` and the
two documents under `docs/` that restate the count are byte for byte what
they were. Nothing was tagged, uploaded, deposited, submitted or opened as
a pull request. No count is repeated in this entry: the figures are in
`results/v2_training_claim/training_claim.json`.

- **Why.** D149 held the typed v2.1 figures to `results/v2/analysis.json`
  and said the episode count of the training paragraph was left unread; the
  wave-9 verifier lists it as its non-blocking item 7. The paragraph
  ("Training evidence" in the README, the last paragraph of the abstract)
  says in how many locked episodes the corrected GRPO policy emits no
  finding of its own, that its priced loss is SFT's, and that it fails the
  registered shape gate.
- **What was found.** The count was true and no committed file produced it.
  `results/v2/qwen8b_postfix_analysis.json` holds the origin decomposition
  of the base and SFT arms; the GRPO rows were appended to
  `results/v2/episodes_8b.jsonl` after it was written and it was not
  rebuilt (no committed script writes it). `results/v2/analysis.json` holds
  the loss side (`h4`), not the origin of a finding. So the sentence rested
  on the rows and on a reader counting them.
- **The artifact.** `scripts/training_claim_gate.py` (`make training-claim`)
  writes `results/v2_training_claim/training_claim.json` from the committed
  rows, standard library only. A finding is the model's when it carries a
  ledger receipt or is an adjudicated warning, the rule the committed
  decomposition states. The priced loss is the `neutral_loss` field of each
  row; nothing is rescored. The shape threshold is read out of the sentence
  of `PRE-REGISTRATION-V2.md` that fixes it. The build stops unless it
  answers to two committed files it did not write: on the base and SFT arms
  it must reproduce the committed decomposition field by field, and the
  mean losses and the SFT-minus-GRPO contrast must be those of
  `results/v2/analysis.json`. The directory is new and outside the sealed
  inputs; it is a post hoc addition under this entry.
- **The gate.** `make training-claim-check`, and
  `tests/test_training_claim_gate.py` inside the test step. Three parts.
  (1) The committed artifact is the one the build writes. (2) Prose against
  artifact, both ways: each registered span must carry the sentence spelled
  from the artifact; every number typed inside a span must be one the
  artifact holds; a restatement of the count in any swept file outside a
  registered span is refused. The words are conditions too: the sentence is
  spelled only while the artifact has no model-origin finding in the arm,
  equal loss on every world and a failed shape gate, so rows that moved
  would fail the prose rather than pass it with a new number. (3) Stale
  paper: `paper/malha.tex` must be the source `paper/arxiv/MANIFEST.json`
  was built from and `paper/malha.pdf` the PDF it records, and where
  `pdftotext` is installed the text of the PDF must print the count as many
  times as the source and with no other value.
- **What is registered.** The README paragraph and the abstract, as asked,
  and the places that restate the same count: the passages of the paper's
  body and appendix (with the median tool calls and the threshold they
  type, the seed range, and the number of collapsed episodes), the SFT
  sentence of the appendix that spells its count in a word,
  `paper/blog.md`, `docs/TRAINING_DIAGNOSTIC.md` and one line of
  `docs/V2_STATUS.md`. The list is `SPANS` in the script and is written
  into the artifact.
- **Limits, stated.** The gate reads the sentences that carry this count
  and not the rest of the training section: the BRL amounts and the
  intervals of the appendix paragraph, and the other lines of
  `docs/V2_STATUS.md` (one of which gives the SFT count in another form),
  are outside every span and stay unread by it. `docs/DECISIONS.md` is not
  swept: it is a log of dated statements. `results/` and `release/` are not
  swept. Without `pdftotext` the PDF is held by the two hashes only, and
  the check prints that. The check is in no tier of
  `scripts/ci_validate.py`; it runs through its test file, as D149's tests
  do. The origin rule is the committed decomposition's, taken as stated;
  this entry does not audit it. The spans are found by anchors typed in the
  script, so rewording an anchored sentence fails the gate until the anchor
  moves with it; that is intended.
- **For the integration.** This entry is the last of the log, so the
  decision-range macro of the paper and `paper/arxiv/PREFLIGHT.json` lag by
  it until the paper is rebuilt, as with every lane's entry; the lane did
  not rebuild the paper. Once it is rebuilt, part (3) holds the new PDF to
  the new source through the regenerated manifest and needs no change. The
  release and Hugging Face indexes do not list the new files until they are
  rebuilt in the D107 order.

Reversal clause: delete `scripts/training_claim_gate.py`,
`tests/test_training_claim_gate.py`, `results/v2_training_claim/` and the
two Makefile targets; the count is then typed and unread again, as D149
left it. No other file depends on them. To register a new restatement of
the count, add a span to `SPANS` and rerun `make training-claim`; to change
what the paragraph says, change the prose and its span together, and the
gate passes only if the artifact supports the new words.

## D161 (wave-10 lane `revenue-field-owner-decision-deepening`) — POST HOC: the two revenue fields of D124 are traced into the filings each world emits; every committed priced row under `results/` is read, not only the files D151 scored; the v1 worlds are looked for and not found; each option of the D136 draft is applied and reversed on a scratch copy and a staged order is drafted; nothing is decided (2026-12-02)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes. No
provider was called. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. The number is the lane's; the integration may
renumber it (`DECISION` in `scripts/revenue_field_lineage.py` is the one
place the generated files take it from).

**What was open.** D151 listed what its evidence did not reach: which field
the article means, the v1 tables, and the rows outside the files it scored.
Neither D136 nor D151 said where each field is in the files a world emits,
so the choice read as one between two internal variables. D136 gave a
reversal for its draft in words and did not exercise it. D151 scored the
files the tables are built from; the shard, floor, OCR and merged files
were not read.

**What was done.** `scripts/revenue_field_lineage.py` writes
`results/revenue_field_lineage/lineage.json`, its rendering
`docs/REVENUE_FIELD_LINEAGE.md`, and two generated drafts under
`migration/revenue_field_staged/`. Figures are generated and are not
repeated here.

1. *The article.* The page the D101 report names was read again
   (`fetch-statute`; the page hash is compared with the one D101 committed)
   and the caput of art. 11 and the three items of art. 12 are excerpted
   into `results/revenue_field_lineage/statute_excerpt.json`. The script
   locates the wording of the base in each item and reports whether the
   article or the contract names a file or record for it. No legal reading
   is made.
2. *The filings.* The ECD and the EFD-Contribuições of every world of the
   two registered designs and of the legacy pool are rendered in memory by
   the generator of the pool (the legacy pool from the source of the tag
   `prereg-v2`), with the file-level defects applied, and parsed with the
   frozen parser. Four revenue figures of the ECD, the documents of the EFD
   the company issued, and the NF-e it issued are compared with both fields
   to the cent.
3. *The census.* Every tracked `.json` and `.jsonl` file under `results/`
   outside the pool, CI and scratch directories is read. A row that stores
   its defects, findings and revenue is scored by the frozen scorer on each
   field. Lines that are copies of a line in a file D151 scored are counted
   as copies.
4. *The v1 tables.* For every world they name, the default build and every
   pair of one substantive and one other class is built from the head and
   from the tag source, and the miss prices on either field are compared
   with the stored loss of the arm that misses everything.
5. *Reversal of the draft.* Each option of D136 is applied to a scratch
   copy and reversed; the staged order (the mechanism first, the default
   second) is compared with the direct option, and the second stage is
   undone alone.

**What it found.** The generated document carries the counts; the
conditions it computes are these. In every world of the three pools each
ECD revenue figure equals the `company.json` field and the documents the
EFD lists as issued by the company sum to the `world.json` field. The two
fields are therefore the revenue of two filed files, and where they differ
the filings of that world disagree with each other. The article does not
name a file or record for the base, and neither does the contract. Every
row of a rebuilt world stores the `world.json` field, in every file read.
Rows whose loss moves exist in files D151 did not score and are listed by
file, line and hash. No world of the v1 tables is identified from any
source the tree can build from; that is a negative result and it stays in
the document. Every option of the draft reverses to a byte-identical
scratch tree, and the staged order gives the direct option's tree.

One correction made during the work is recorded in the document: the first
run selected the company's documents in the EFD by `IND_OPER`, which the
two generators code in opposite senses; the selection is by `IND_EMIT`.

**The resolution.**

1. Nothing is decided. The owner decides (D136, resolution 1). No draft
   patch is applied; `migration/revenue_field_draft/OWNER_DECISION.json`
   does not exist and the check fails if it does.
2. The lane's reading of D136 and D151 is not changed. What changes is the
   statement of the question: it is which filing's revenue prices the fine
   when the two filings of one period disagree. That is a legal judgment
   and no measurement here bears on it.
3. `migration/revenue_field_staged/STAGED_DRAFT.md` is a draft of an order
   in which each stage is undone alone: a label sidecar that edits no
   frozen file, then the mechanism with every default as it is, then the
   default. It adds no patch; the patches are D136's. The sidecar
   `FIELD_LABELS.draft.json` is a draft and no reader uses it.

**What it does not show.** Which filing's revenue the article means. A
legal definition of the term: none was read into the tree, and the
sources tried for it did not return it. Whether a real ECD or EFD carries
the base in a record the modelled layouts leave out. The v1 tables on the
other field, or a bound on their move. The rows of the pools the script
does not rebuild. Any stage of the draft on the tree itself: no suite was
run on a patched copy, and the byte-identical default of the mechanism is
D136's measurement on one world. That a reversal of the patches takes back
the rebuilds and the advanced base an adoption would need; those are
commits. The full suite and `make validate` were not run in this lane.

**What is added.** `scripts/revenue_field_lineage.py`,
`results/revenue_field_lineage/lineage.json` and `statute_excerpt.json`,
`docs/REVENUE_FIELD_LINEAGE.md` (generated),
`migration/revenue_field_staged/STAGED_DRAFT.md` and
`FIELD_LABELS.draft.json` (generated), `tests/test_revenue_field_lineage.py`,
`make revenue-field-lineage` and `make revenue-field-lineage-check`, one
paragraph in `docs/COVERAGE.md` and one in `docs/REPRODUCTION.md`. The tests
type no figure. The script reads the two fields by keys built at run time,
so the D124 reader list does not change; a test holds it to that.

**Reversal.** Delete the script, the test, `results/revenue_field_lineage/`,
`migration/revenue_field_staged/`, the generated document, the two Makefile
targets and the two prose additions. No other file depends on them and no
registered number moves either way. If a filing figure is shown to be read
from the wrong record, or a priced row to be missing from the census, the
affected part is withdrawn and rebuilt. If the owner writes a decision, it
is a new dated entry and this one is not edited.

## D162 (wave-10 lane `seed521-lineage-migration-package`) — POST HOC: the correction draft of the seed-521 adoption build is built over the whole designs and read cell by cell; both migration paths are walked forward and back in a scratch clone; the rule, the artifact and the owner's file are attacked with controls; the owner's choice is put in one generated package; nothing is adopted (2026-12-02)

**Status.** Post hoc, exploratory, not registered, continuing D110, D122,
D123, D124 and D152. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. `scripts/v3x_adoption.py`, its protocol, `ADOPTION.json`,
`ADOPTION_POSTANCHOR.json`, `ANCHOR_CAUSE.json` and `ADOPTION_LINEAGE.json`
are byte for byte what they were. No agent or API was called, no committed
row is rewritten and no reported number changes. Every reading is a field of
`results/v3x_seed521/OWNER_PACKAGE.json`, written by
`scripts/v3x_seed521_owner_package.py build`; figures are in its rendering,
`docs/V3X_SEED521_OWNER_PACKAGE.md`, and are not repeated here. The number is
the lane's; the integration may renumber it (`DECISION` in the script is the
one place the generated files take it from).

**What was open.** D152 closed the cause of the false anchor as an analysis
and left three things as expectations. A build of the correction draft over
the whole designs was "expected, not built". The prediction was checked on
the worlds D152's field measurement reaches, so a world that measurement does
not see would have been missed. And the drafts under `migration/` had been
applied to scratch copies but never taken back, so no rollback had been
shown. The wave-9 verifier lists seed 521 as open with the owner; there was
no single file saying what the owner can choose and what each choice runs.

**What was done.** One script, four parts; it defines no generator, loss,
scorer or rule and imports the committed ones.

- W. `build_artifact` of `scripts/v3x_adoption.py`, unchanged, is run over
  both designs twice: with the child as committed and with the child the
  draft produces (substituted in memory; the file on disk stays the hashed
  one). The first build is compared with `ADOPTION.json` as bytes. The second
  is compared block by block with `ADOPTION_POSTANCHOR.json`. The per-world
  rows of the two builds are compared in every generator, engine, world and
  arm cell, and the set of cells whose loss differs, with the amounts, is
  compared with the cells `ADOPTION_LINEAGE.json` predicts. A placebo edit of
  the revenue line (another hash, the same field) is read on the reached
  worlds and on one world per design whose fields are equal.
- M. A sparse clone of the repository at HEAD is made under
  `results/generated/` and both paths are walked in it: the correction draft
  (apply, reverse, apply, what the guards say, the patched file's own child
  and a three-seed build of it, the new protocol committed before a build,
  the commit reverted), and the generator drafts (apply both, what the guards
  say, two smoke seeds, reverse-apply, checkout and clean). Each step records
  what was observed; a guard that stays silent is recorded as silent.
- A. Attacks, each group with controls: `decide()` against a restatement of
  the protocol's rule over every combination of readings, and mutants of it;
  tampered copies of `ADOPTION.json` against seven checks that rebuild no
  world; forged owner files against the rules below; the placebo and the
  control worlds of W. An attack whose target text is missing, or a control
  that fails, is `vacuous` and the build exits non-zero.
- O. Four options (`K_keep`, `P_patch`, `G_adopt_gen3`, `W_withdraw`) with
  what each requires, the commands forward and back, and the step of M or W
  where it is rehearsed. The owner's file is
  `migration/seed521_owner/OWNER_DECISION.json`; a person writes it. `run`
  refuses without it.

**What it found** (`closure.checks`; all hold).

- This environment rebuilds the artifact of record. The committed child's
  build is `ADOPTION.json` byte for byte
  (`W_whole_designs.committed_child`); this is the positive control of
  everything W compares.
- The draft over the whole designs restates the registered-input reading.
  Every block equals `ADOPTION_POSTANCHOR.json`, no verdict differs from the
  artifact of record, and the leaves at which the build differs from
  `ADOPTION.json` are the ones D152 explained (`W_whole_designs.draft_child`).
  D152's expectation is now a measurement.
- No cell outside the predicted ones moves. Across every cell read under
  both children the losses that differ are exactly the cells and amounts the
  lineage artifact predicts, nothing but the loss differs anywhere, and no
  world outside the reached ones has a moved cell
  (`W_whole_designs.cell_by_cell`). This reading goes through the emitted
  files and the adoption child, not through D124's `measure_world`, so the
  caveat D152 stated about that function is closed for the two designs.
- The effect is the field, not the edit. The placebo child reads every world
  as the committed child does; the draft child moves the reached worlds and
  no control world (`W_whole_designs.placebo`).
- Both paths can be taken back, and one stated rollback was wrong.
  Reverse-applying the generator drafts with `git apply -R` exits zero and
  leaves an empty `src/malha/forge/gate.py` behind (step `G4`); the rollback
  that restores the tree is a checkout and a clean (step `G5`). The package
  gives that one.
- Two guards are narrower than their names. `scripts/v3x_adoption.py build`
  does not refuse a changed script: it checks the protocol file only and
  records the change in the artifact (step `P4`). The frozen gate does not
  cover that script; the lineage check and the protocol-hash test are what
  see the draft applied (step `P3`). With the generator drafts applied the
  frozen gate refuses (step `G2`).
- Every attack is refused and every control accepted
  (`A_attacks.summary`). One refusal is by the hash pin alone: the same
  tamper written into both `ADOPTION.json` and `ADOPTION_POSTANCHOR.json`
  passes every check that compares them; a tamper that also rewrote the pins
  would be seen only by a rebuild, which W ran for the first file.

**The resolution.**

1. *Nothing is adopted and no draft is applied.* `ADOPTION.json` stays the
   artifact of record with `X1_anchor` false; `src_adoption_now` stays
   deferred on its four preconditions; seed 521 and D056's condition are
   where D099 left them. `make seed521-owner-check` reports
   `awaiting_owner_decision` and fails if a draft is applied without a valid
   owner file.
2. *The lineage question is closed for the two designs at clean scans and
   the neutral profile.* What stays open is the owner's: the option, and
   with it the revenue field (D136).
3. *The lane's reading is recorded as a reading* (`lane_reading`): keep for
   the correction draft, now on a measurement instead of an expectation;
   defer for the generator drafts, which is what the rule returns.
4. *The whole-design build of the draft child here is not the build D123
   asked a protocol for.* It was run in memory to check an expectation, it
   was not blind, and it writes no artifact of its own; if the owner chooses
   `P_patch`, the protocol draft under `migration/seed521_owner/` says so.

**What it does not show.** `mild_scan` and `noisy_scan`; any agent; any
profile other than `neutral`; the suite against the patched generator at
this head; the legacy pool 501-530 under its own generator version. Seed 521
is read here as a smoke seed by this tree's two generators with the class
draw, which is not the legacy world D069 traced; its readings are in step
`G0` and `G3` and nothing is concluded from them. The owner file's
`decided_by` is not verified: it is whoever committed it. `run` was
exercised on this tree only as a refusal. The worlds were built with the
interpreter of a sibling checkout's environment, read-only; the artifact
holds no platform reading.

**What is added.** `scripts/v3x_seed521_owner_package.py`,
`results/v3x_seed521/OWNER_PACKAGE.json`,
`docs/V3X_SEED521_OWNER_PACKAGE.md` (generated),
`migration/seed521_owner/ADOPTION_CORRECTED_PROTOCOL.draft.json` (generated,
not in force), `tests/test_v3x_seed521_owner_package.py`, four Makefile
targets (`seed521-owner-package`, `seed521-owner-check`,
`seed521-owner-rehearse`, `seed521-owner-status`) and §12 of
`docs/V3X_SEED521_ADOPTION.md`. The tests type no figure, build no world and
make no clone. The decision-range macro of the paper is not regenerated in
this lane; as in earlier waves that is left to the integrated head, and
until then `make provenance-gate` and the decision-range test report the new
entry.

**Reversal.** If a clone does not rebuild the artifact (`build --check`), or
rebuilds a closure check false, the affected finding is withdrawn for that
clone's platform and D152 stands as it was, expectations included. If the
owner writes a decision file, that file and its dated entry supersede the
lane's reading. Removing the script, the test, the artifact, the generated
note, `migration/seed521_owner/`, the four targets and §12 restores the
previous state; no registered artifact depends on them.

## D163 (wave-10 lane `fp-blind-review-execution-infrastructure`) — POST HOC: what the false-positive hand review needs before a person starts is written and run on placeholder codes: a rater's return and its import, a trail sealed against the closure, an analysis plan fixed before any verdict, an adjudication count, and the owner's packet with a decision file and a go / no-go reading; the reading in force is `no_go`; still no human verdict (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no sealed result input and no earlier entry of this file. No
file of `fp_protocol.INSTRUMENT_FILES` and no issued file is edited, so the
D116 pin and protocol hash are the ones committed (a test asserts it). No
episode was run or rescored and no reported number changes. Numbers are not
repeated here; `results/v22/fp_audit/execution/` holds them.

- **What was open.** The wave-9 verifier reports no blocking finding and
  lists "no human FP verdict" as open by design. D116, D137 and D144 left
  four things to a person's first day: how a rater on another machine hands
  files back, a trail outside a dry run, what is done with `undecidable`,
  with a disagreement and with the position association D144 reported, and
  what exactly the owner is asked. This entry writes those. It does not close
  the open item and cannot.
- **New script, `scripts/fp_execution.py`**, and its directory.
  1. *Return and import.* `return-pack` puts a rater's sheet, attestation,
     session log and origin guesses in one archive with a manifest of the
     protocol hash, the pin and the packet digest; `return-import` puts them
     in place only when the member list, the hashes, the schema of D144, the
     intake check of D071, the session log, the guesses and the destination
     all pass. It never overwrites and refuses after a lock or a closure.
  2. *Trail.* The chain of D137 written for a real review by
     `trail-record`, sealed by `trail-seal` in an anchor that names the
     closure's hash, read by `trail-verify`.
  3. *Analysis plan*, `ANALYSIS_PLAN.json`, hashed, written while
     `fp_audit.json` says `not_done`: readings A1 (`undecidable` either
     way), A2 (bounds over disagreements), A3 (resolved codes, beside the
     estimate), A4 (second rater), A5 (halves of the sheet and a permutation
     p within cell), and a reporting rule. The estimate of D064 is not
     replaced. `sensitivity` computes the readings and is refused without a
     closure or after a file changed. `adjudication` counts disagreements
     and, under the owner's `adjudicate`, exits 1 while one across the
     defensible boundary is open.
  4. *Owner's packet.* `OWNER_PACKET.md`, `OWNER_DECISION.template.json`,
     and `preflight`, which reads the committed records of D116, D137, D144
     and this entry with the decision file. `OWNER_DECISION.json` is absent;
     the reading is `no_go (awaiting_owner_decision)`, exit 2.
  5. *Dry run.* `EXECUTION_DRY_RUN.json`: every tool on placeholder codes,
     each rater in a directory of its own, with a control per refusal.
  Targets: `fp-execution`, `fp-execution-check`, `fp-execution-preflight`.
  `tests/test_v22_fp_execution.py` compares the committed files byte for
  byte and tries decisions that must each be refused.
- **The order of the items.** Not redrawn. The plan states the smallest p
  of D144's table with its adjustment for the number of columns tested, and
  A5 is computed whatever those say.
- **What this is not.** No verdict and no guess was entered by a person and
  none is committed from a program; placeholder codes are a function of a
  fixed string and an item id, under ids the intake check refuses in the
  repository. `verdicts/` and `reconciliation/` hold no reviewer file. The
  plan is post hoc and exploratory, not a registration. None of the new
  commands is a step of the protocol: no handout names them. `go` would mean
  a person may be handed a packet and nothing else.
- **Limits.** No packet was built in this lane: in the dry run a return's
  packet digest is supplied as the one the manifest expects, so
  `return-pack --packet` on a real packet was not exercised. The readings
  ran on one hash pattern and on forced patterns. A decision file cannot
  show that a person wrote it; the check refuses a model's name and no more.
  The anchor is tamper-evident only against the commit that holds it.
  `scripts/rebuild_v22.sh` does not run this script, so
  `results/v22/WRITERS.json` is untouched.
- **Left to the integration.** A new directory under
  `results/v22/fp_audit/`: release layers that list that tree are refreshed
  in the closing order, not here. The decision-range macro and tag statement
  are not rebuilt. If another wave-10 lane took D163, one is renumbered, and
  `DECISION` in `scripts/fp_execution.py` set, then `make fp-execution`.

Reversal clause: delete `scripts/fp_execution.py`,
`results/v22/fp_audit/execution/`, `tests/test_v22_fp_execution.py`, the
three Makefile targets and `docs/W10_FP_EXECUTION_REPORT.md`. D144 is then as
it was. If the owner prefers other readings, the plan is replaced by a dated
entry before the first verdict; after a first verdict it is not edited, and a
changed reading is reported beside the planned one. If an instrument file
changes, the protocol hash moves and `preflight` reads `a_record_is_wrong`
until `make fp-execution` is run again; that is not a reason to loosen it.

## D164 (wave-10 lane `adversarial-w9-release-audit`) — POST HOC: the wave-9 integrated head read against its own claims; the head stands as closed; the paper no longer calls the PDF of the public v2.1 package "this PDF"; the availability paragraph, the counts beside the v2.1 amounts and three more first-read files are held by tests; the README states the D150 split beside "the whole margin" without a figure (2026-12-02)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. What was read, what was run and what was not is in
`docs/W10_ADVERSARIAL_AUDIT.md`; no count is repeated here.

- **Why.** The wave-9 verifier's report is `ready` with no blocking
  finding, and its non-blocking notes 1 to 7 have lanes of their own this
  wave (the refusals of the closing wrapper, the stored run of the final
  head and its CI tier, the lagging offline proof, the skip profile, the
  guards of D150, the training paragraph's count). This lane read the same
  head as an opponent would and kept to what those lanes do not touch.
- **Corrected: the paper called an older PDF "this PDF".** The
  availability paragraph of `paper/malha.tex` lists what is under
  `corrected/` in the public Hugging Face dataset and counted "this PDF"
  among it. The committed observation of that dataset
  (`release/hf-v2.2/REMOTE_STATE.json`) lists one PDF there, a draft, in a
  repository last changed before the paper's date line, and the same
  paragraph says the package predates v2.2. The words are now "an earlier
  draft of this paper". `tests/test_w10_adversarial_audit.py` holds the
  paragraph to the observation: the dataset it names is the one observed,
  public, and each thing it lists is a path under `corrected/`; it also
  holds that no upload receipt exists and that the observation lists no
  v2.2 path, which is what "not yet part of it" says. The observation is a
  committed file of one moment, not a reading of the hub now.
- **Stated, not rewritten: "nothing is on Hugging Face".** D109, D120,
  D141, D154 and the wave reports say it in those words. The same observation
  shows a public dataset with the v2.1 package and worlds. What
  the sentences mean, and what the files show, is that nothing of v2.2 was
  uploaded and no upload was made by any wave of this program. The earlier
  entries are append-only and stay; from this entry on the wording is
  "nothing of v2.2 is uploaded".
- **Corrected: the counts beside the v2.1 amounts were typed and unread.**
  D149 held every BRL amount of the README's v2.1 block. The episode count
  of the leak-free rerun, the number of locked worlds with their seed
  range, the number of noise regimes and the number of defect classes sat
  in the same sentences with no test. `tests/test_v21_typed_figures.py`
  now derives each from the curated rows, the analysis file and
  `taxonomy.json` (read, not edited). All agree; no figure changed. A
  second test holds what the count leaves unsaid: the raw file D050 keeps
  holds attempts that ended in a provider error, and the curated rows are
  exactly its error-free rows.
- **Corrected: three first-read files were not claim surfaces.**
  `scripts/release_ordering.py invariants` searches a list of files for a
  sentence saying the folder was uploaded. `llms.txt`, `.zenodo.json` and
  `paper/blog.md` were not on it, while `docs/W9_ADVERSARIAL_AUDIT.md`
  reads as if the first two were. They are added; none carries such a
  sentence, and a control shows the sentence is found in each. The pattern
  is unchanged and remains narrow: it knows a few verbs, and a sentence
  with "after", "when" or "no" anywhere in it is taken as no claim. That
  limit is stated, not removed.
- **Added to the README: the D150 split beside "the whole margin".** The
  README, `llms.txt`, `CITATION.cff`, `.zenodo.json` and `paper/blog.md`
  say the whole H5 margin is a date format. On the mean that is exact.
  D150 put an interval on the ratio and `docs/HANDOFF.md` asks the reader
  to look at it first, but the README did not mention D150. One paragraph
  now does, with no figure: what holds on the mean, that the interval of
  the ratio reaches below one, that the residual is not resolved, and that
  nothing in it favours the agent. The test holds each clause to
  `results/v22/posthoc_h5_counterfactual/h5_counterfactual.json` and fails
  if the artifact reads otherwise. The registered reading, the headline and
  the paper are not changed; D150 stays out of the paper.
- **Looked at and left.** The one-second tie and the verdict over every
  live episode (D147) were read against the code and the committed
  statements; three things an opponent would press are in the audit note,
  each with what the files or the entries say of it. The Hugging
  Face gate with a lagging row, the fixed-point record, the receipts and
  the old draft under `docs/article/` are there too.
- **What this does not show.** It is one worker's reading with focused
  tests. The full suite, the closing order, the rebuilds and the PDFs were
  not run. The paper source changed by one phrase, so the PDFs, the arXiv
  manifest and the preflight are stale on this branch until the integration
  rebuilds them, and every layer of the D107 order is stale by construction.

Reversal clause: put "this PDF" back in the availability paragraph and
delete `tests/test_w10_adversarial_audit.py` to return the paragraph to what
no test read; remove the three paths from `CLAIM_SURFACES` in
`scripts/release_ordering.py` to return the gate to its list of D107; delete
the two tests added to `tests/test_v21_typed_figures.py` to leave the counts
unread; delete the README paragraph headed "The whole margin" to leave D150
out of the README. If a later wave puts D150 in the paper, the one line of
the test that holds it out is changed by that wave's entry. Every reversal
outside `results/ci/` restarts the D107 order.

## D165 — wave-10 integration: ten lanes merged, entries renumbered, wave 9 archived with the stored run of its pushed head, the open wave is wave 10, a text comparison of wave names in the runbook repaired, and the closing order walked with the wrapper as D155 and D156 left it (2026-12-02)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, with the append-only gate of
D135). The integration ran no agent episode and rescored none; no provider was
called; no registered point, interval, decision or status changes. Numbers are
not repeated here. Nothing was tagged, uploaded, deposited, submitted or opened
as a pull request. What was validated on the integrated tree, and what was not,
is in `docs/W10_INTEGRATION_REPORT.md` and in the files under `results/ci/`.
This entry does not say the wave-10 head is closed: that is what
`make closure-fixedpoint-check CLOSURE_WAVE=w10` prints at the head you read,
and the outcome of the closing run is in `results/ci/W10_CLOSING_OUTCOME.md`
if that file is about this head, and nowhere if it is not.

- **What was merged.** As merge commits on `hillclimb/w10-integrated-malha`,
  each from the wave-9 head (`5cb5770d2`), in this order:
  `closure-fixedpoint-refusal-ledger`, `hf-offline-proof-lag-repair`,
  `final-head-evidence-ci-tier`, `skip-profile-reconciliation`,
  `h5-guard-sensitivity-hardening`, `training-count-claim-gate`,
  `revenue-field-owner-decision-deepening`,
  `seed521-lineage-migration-package`,
  `fp-blind-review-execution-infrastructure`, `adversarial-w9-release-audit`.
- **What was not merged.** No lane was rejected. The decision-range macro
  and the tag statement were taken from no lane and are rebuilt once here.
- **Renumbering.** Every lane appended an entry numbered D155. By the D067
  rule they are numbered in merge order: D155
  (`closure-fixedpoint-refusal-ledger`, merged first and unchanged), D156
  (`hf-offline-proof-lag-repair`), D157 (`final-head-evidence-ci-tier`), D158
  (`skip-profile-reconciliation`), D159 (`h5-guard-sensitivity-hardening`),
  D160 (`training-count-claim-gate`), D161
  (`revenue-field-owner-decision-deepening`), D162
  (`seed521-lineage-migration-package`), D163
  (`fp-blind-review-execution-infrastructure`), D164
  (`adversarial-w9-release-audit`). Each of the nine was renumbered on a
  preparation commit before its merge, in the entry and in every file of the
  lane that states the number; generated files that state it were then
  checked against, or rebuilt by, the lane's own script on the merged tree.
  No entry merged before wave 10 was renumbered. The entries keep the dates
  their lanes wrote; D163 carries a later date than D164 and D165, which the
  append-only gate prints as a note.
- **A consequence of the renumbering that is stated, not hidden.** The
  analysis plan of D163 (`results/v22/fp_audit/execution/ANALYSIS_PLAN.json`)
  states its entry's number, so its bytes and its hash differ from the ones
  the lane committed; the files that quote the hash were rebuilt by
  `make fp-execution`. No verdict of a person exists, so no verdict was
  given under the earlier bytes. The plan a reviewer is later held to is the
  one in this tree.
- **Wave-9 verifier report.** Verdict `ready`, no blocking finding, so the
  integration had none to close. Its non-blocking items: 1 (the faults of
  the wrapper in its first real use) is D155; 2 (the offline-proof row
  lagging) is D156; 3 and 4 (the hosted run of the pushed wave-9 head
  observed and not stored; the final-head check in no tier) are D157 and
  the stored run below; 5 (local skips against hosted ones) is D158; 6 (the
  guards of the D150 build) is D159; 7 (the training paragraph's count held
  by no gate) is D160; 8 is open by design and unchanged, with D161, D162
  and D163 preparing the owner's choices and making none of them. D164 is
  no item of that report: it is a second reading of the wave-9 head.
- **The hosted run of the pushed wave-9 head is stored.** D157 pinned the
  run and left the storing to the integration. `make ci-final-head-dry-run
  FINAL_HEAD_WAVE=w9` and then `make ci-final-head FINAL_HEAD_WAVE=w9` read
  it once; the observation and both receipts are under
  `results/ci/final_head/w9/` and `make ci-final-head-check` reconciles them
  with the slot receipts of the commit they were run on.
- **Wave 9 archived.** By the rules of `results/ci/README.md` for a later
  wave: the files of the slot at the pushed wave-9 head are copied unchanged
  to `results/ci/w9/`, the wave is in `ARCHIVE` of
  `results/ci/receipt_index.py`, and its entry in `WAVES` of
  `results/ci/closing_record.py` is pinned to the commit the receipts were
  run on. `--check --wave w9` re-renders `results/ci/W9_CLOSING.md` byte for
  byte. The stored observation of the pushed head and its two receipts are
  copied to `results/ci/w9/` under the names `observe-final` uses, as for
  wave 8. `results/ci/walks/w9.jsonl` and `results/ci/W9_CLOSING_OUTCOME.md`
  stay where they are and are not edited (D155 reads them in place). The
  index, the per-wave labels, the skip reconciliation and the skip profile
  of D158 were re-rendered.
- **A fault found by opening wave 10, and repaired.**
  `results/ci/closure_runbook.py` refused an open wave when an earlier wave
  had a record and was not archived, and compared wave names as text. As
  text `w7` is not before `w10`, so for wave 10 the refusal could not fire
  for any one-digit wave; the negative control of
  `tests/test_closure_runbook.py` failed as soon as the open wave was named
  `w10`. Waves are compared by number now, and `open_waves` sorts by number.
  The control is unchanged apart from the name of the open wave and passes.
  Until this wave no open wave had two digits, so no earlier closing was
  judged by the faulty comparison.
- **Tests adapted, none loosened.** The scratch-repository tests of
  `tests/test_closure_runbook.py`, `tests/test_closure_fixedpoint.py` and
  `tests/test_closure_fixedpoint_refusals.py` that exercise an open wave
  walk wave 10, since wave 9 is archived; no assertion about what an
  archived wave may be is relaxed, and the tests of D155 that read the
  wave-9 ledger and outcome still read them. Lanes D155 and D156 each moved
  the positions of one test's commits; the merged test asserts both lanes'
  conditions.
- **Four lanes failed the privacy gate on their own files.** `make
  privacy-gate` on the merged tree named five literals: a made-up mailbox of
  a scratch commit in `scripts/v3x_seed521_owner_package.py` (twice) and in
  `tests/test_skip_profile.py`, a made-up rater id in
  `tests/test_v22_fp_execution.py`, and a made-up home path in
  `tests/test_closure_fixedpoint_refusals.py`. None is a person's or a
  machine's. They are written the way the tree already writes such
  fixtures, as two string pieces, with the same value at run time; the gate
  and its allowlist are unchanged. The owner package of D162 hashes its
  script and was rebuilt for that reason.
- **One lane failed the provenance gate on its own file.** The scan of
  D139 for a program that writes a ref named `scripts/skip_profile.py`
  (D158): it deleted one ref in the stand-in repository it has just
  initialised, after a fetch that had copied the remote's `HEAD` pointer as
  a branch. The fetch now excludes that pointer with a negative refspec and
  writes no ref by hand; the stand-in holds the same refs. The scan and its
  list of declared sites are unchanged, and `make skip-profile-check` reads
  the committed replay record as consistent.
- **The rehearsal of D162 depends on the name of the branch it is built
  on, and that is stated.** The package walks both migration paths in a
  scratch clone and runs the frozen gate there after a rehearsal commit. On
  a branch named as an integrated head the clone carries that name as a
  ref behind its detached head, the gate reads it as a later integrated
  head that the record lacks, and two rollback steps are recorded as not
  holding; built twice so, the package said so both times. The package in
  the tree was built with the local branch under another name for the
  length of the build, which is the condition the lane built it in; the
  script and the gate are unchanged. The steps say that the frozen paths
  are intact after a rollback in a clone that knows no integrated head
  beyond the record; they do not say the gate passes in every clone.
- **Generated files rebuilt on the merged tree.** The lineage report of
  D161 counts the tracked files under `results/` it reads, and other lanes
  added files there; it was rebuilt and only that count moved. The owner
  package of D162, the files of D163 named above, and the artifact of D160
  where it names its entry were checked against, or rebuilt by, their
  scripts.
- **Frozen-base record advanced.** `scripts/frozen_base.py advance` appended
  the wave-9 head as pushed. The frozen paths are identical between the two
  heads.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs (the sentence of D164 and the macro changed their
  source), the arXiv manifest, the `prereg-v3` certificate where an input it
  hashes moved, then in the D107 order the release indexes, the paper
  preflight, the cross-gzip receipt and, as step 3b of D156, the offline
  proof measured from the commit the index names.
- **The closing order is walked with the wrapper as D155 and D156 left
  it.** D155 was shown in scratch repositories only; this is its first use
  on a real head, and D156's step 3b its first inside a real walk. Every
  walk, a failed one and a call that stops included, is a row of
  `results/ci/walks/w10.jsonl`, and the outcome is rendered from that ledger
  into `results/ci/W10_CLOSING_OUTCOME.md`. The tracked report names the
  outcome file and types no outcome: the report is source, and an edit of it
  after the receipts restarts the order. If the wrapper fails on the real
  head in a way its tests did not show, the head then fails
  `make closure-fixedpoint-check`, and what happened is in the ledger; no
  check is edited to pass.
- **`prereg-v3` is not pushed unless the certificate says so.** The
  integration reads `make prereg-v3-certificate-gate` at the merged tree. A
  verdict other than a permitted push means no tag is pushed; the
  integration writes no owner decision, makes no tag and moves none. What
  the gate printed is in `docs/W10_INTEGRATION_REPORT.md`.
- **Not done.** Nothing is on Hugging Face. Nothing was submitted to arXiv
  and no pull request was opened. No human false-positive verdict exists and
  the reading of D163 in force is `no_go`. No open frontier cell was
  advanced. The revenue-field choice is not made (D161 traces and stages; it
  applies nothing). Seed 521 is not adopted (D162 packages the choice).
  Wave 6 has no record, and the wave-7 record is not on the wave-7 branch.
  The D150 table is not in the paper. The hosted run of the pushed wave-10
  head can only be stored by a later commit, as D157 states.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. To withdraw the archiving of wave 9, revert the
commit that adds `results/ci/w9/` (the open entries are then waves 9 and 10
again, and the runbook refuses wave 10 until wave 9 is archived). Reverting
the commit that advances `results/provenance/frozen_bases.json` makes the
gate report the record stale again. To withdraw the comparison of waves by
number, restore the one line of `results/ci/closure_runbook.py`; the control
for an unarchived earlier wave then fails for wave 10 and every later wave.
To restore the five literals, join the string pieces; the privacy gate then
fails. Every reversal outside `results/ci/` restarts the D107 order.

## D166 (wave-11 lane `skip-profile-final-head-repair`) — POST HOC: the wave-10 head was pushed closed with the skip-profile rendering stale and its suite red on two tests; the rendering no longer lists the top-level receipt slot, which the closing order rewrites after the receipts, and `make closure-verify` runs the check at the closed head; the red run stays what it is (2026-12-03)

Post-freeze entry, post hoc, repairing D158. No frozen file is edited: nothing
under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`,
`taxonomy.json` and no sealed result input. No receipt, closing record,
archived file, walk ledger or replay record is changed, and no earlier entry
of this file. No episode was run or rescored and no provider was called. No
registered point, interval, decision or status changes. The two generated
files that carry the number of the last decision
(`paper/tables/provenance_macros.tex`, `results/provenance/tag_statement.json`)
are not rebuilt in this lane; the integration renumbers the wave's entries
(D067) and rebuilds them, and `SLOT_DECISION` in `scripts/skip_profile.py`
carries this entry's number into the rendering and moves with it. This entry
answers the one blocking finding (B1) of the independent verifier of the
wave-10 head.

- **What was wrong.** The wave-10 integrated head `4a2db80b6` fails
  `tests/test_skip_profile.py::test_the_gate_holds_here` and
  `::test_the_rendering_is_generated_and_types_no_figure`, and
  `make skip-profile-check` fails there with
  `results/ci/skip_profile/README.md: not the rendering of the records and
  receipts`. The lane reproduced both failures in a clone of that head before
  changing a file, with every other test of the file passing. The verifier
  reports the same two failures in a full run of the suite in a fresh clone
  and in both jobs of the hosted run of that head, and reports the check
  passing at the receipt commit `c51f9cbf8` and failing from the step
  `commit_receipts` (`f9ad4af33`) on. This lane did not read GitHub and ran
  no full suite; the hosted run is the verifier's observation, not this
  lane's.
- **Why.** D158 rendered, beside each replay record, every receipt run on
  the replayed commit, wherever it was filed. When the record was made the
  top-level slot `results/ci/` still held the wave-9 receipts, byte copies of
  the archived ones, so the file listed them twice: once in the slot and once
  under `results/ci/w9/`. The closing order of wave 10 then wrote the
  wave-10 receipts into the slot and committed them. The slot's rows were now
  of no receipt, and nothing rendered the file again: it is under
  `results/ci/`, the steps after the receipts change `results/ci/` only, and
  the receipts had run the suite at the commit before. D158 says the file
  must be rendered again when a wave is archived; it did not see that the
  closing order moves the slot too. The integration's focused tests at the
  final head did not include this file.
- **What this means for what was claimed.** The three receipts of wave 10
  are green and are about the contents of `c51f9cbf8`. The pushed head
  differs from that commit under `results/ci/` only, which is what the
  closing record says and is true. It does not follow that the suite passes
  at the pushed head, because one file under `results/ci/` was compared by a
  test with other files under `results/ci/`. `make closure-fixedpoint-check`,
  `make closure-verify` and `make release-order` all passed at a head whose
  suite was red. Under D157 the hosted run of the final head is to be stored
  once the wave is archived. That run is a failure. It is stored as a
  failure or not at all; this entry does not relabel it, edits no receipt,
  and makes no check pass on it. Whether `ci-final-head-check` is to accept
  a stored red run of wave 10 with this entry as its explanation, or the
  wave-10 order is walked again on a repaired head first, is the
  integration's to decide and to write down.
- **The repair.** `scripts/skip_profile.py` renders the archived receipts
  (`results/ci/<wave>/`) and never the slot: `rendered_receipts` is what the
  file is made from, in `--check`, in `render` and in `replay`. This is the
  rule `scripts/skip_reconciliation.py` already follows for its two files
  (D127). The file says in its first paragraph and under "What this does not
  say" that the slot is not listed and why. The gate is not narrowed:
  `--check` still loads the slot's receipts, still requires every recorded
  skip in them to be a test its site reaches, and still holds a slot receipt
  run on a replayed commit to the record. Only the rows are gone, and at this
  head they were duplicates of rows that stay. The file was rendered again;
  against the committed one it loses the slot's rows and gains the two
  sentences, and no other line moves. No replay was run again: the record
  `replay_c928b7f80f1f.json` is the same bytes.
- **The other half.** An archive directory is written once, in a source
  commit, before any receipt of the head that holds it, so a file made from
  the archive cannot move between the receipts and the push. To hold that
  and not only say it, `results/ci/closure_runbook.py` adds
  `make skip-profile-check` to the gates `make closure-verify` runs at a
  closed head. The check builds no clone and runs no test. It is not added
  as a step of the D107 order: a step that wrote the file after
  `commit_receipts` would repair the symptom at each closing, and the file
  would still depend on a slot the same order rewrites.
- **Controls** (`tests/test_skip_profile.py`, each in a copy of
  `results/ci/`). The committed file passes the gate with the slot as it is
  now, with the slot set back to byte copies of the replayed commit's
  receipts, which is the state before the closing order, and with no slot;
  the bytes are the same in all three. A file rendered with the slot's rows,
  which is the file D158 committed, is refused with the slot it was rendered
  from and refused again once the slot is replaced, and passes after
  `write_rendering`, when it is byte for byte the committed file. A dropped
  row, an added slot row, the missing slot sentence, an empty file and an
  absent file are each refused and each pass once rendered again. A hosted
  receipt in the slot, run on the replayed commit and given a skip its
  profile did not record, is refused while the file is current.
  `closure_runbook.verify` returns its refusal when the skip-profile check
  is the one command that fails.
- **Limits.** The lane ran `tests/test_skip_profile.py`,
  `tests/test_closure_runbook.py`, `tests/test_skip_reconciliation.py`,
  `scripts/skip_profile.py --check`, `scripts/skip_reconciliation.py
  --check`, `results/ci/receipt_index.py --check` and `ruff` on the files it
  touched. It ran no full suite, no `make validate`, no closing order and no
  hosted job, so it does not show a green run of any head: that is the next
  walk of the D107 order and the hosted run of the head it pushes. The
  verifier's note that no step of the closing order runs the suite at the
  final head stands. This entry guards one file. A second committed file
  under `results/ci/` that a test compares with the slot would fail the same
  way, and nothing here finds it in advance. A receipt of a replayed commit
  that is only in the slot has no row until its wave is archived; archiving
  is a source-side commit, and the file is rendered again there, as D158
  already requires. Editing `results/ci/closure_runbook.py` moves its digest
  in `results/ci/RELEASE_CLOSURE.json`; this head is not a closed head, and
  the order is walked again at the integrated one.

Reversal clause: in `scripts/skip_profile.py` make `rendered_receipts` return
`all_receipts`, render the file again with `make skip-profile-render`, drop
the last entry of `VERIFY` in `results/ci/closure_runbook.py`, restore the
two help lines of the `Makefile`, remove the paragraph this entry adds to
`docs/CI-COVERAGE.md` and the clause in the table of
`docs/RELEASE_ORDERING.md`, and delete the tests under the heading "the
slot (D166)". The rendering then goes stale again at the next closing order
unless a step renders it after `commit_receipts`. D158 stays in force either
way. Every reversal outside `results/ci/` restarts the D107 order.
||||||| 4a2db80b6

## D167 (wave-11 lane `slot-receipt-general-guard`) — POST HOC: the tests that can read `results/ci/` are a tier, the tier is a gate of a closed head, and the inference from the receipt commit to the final head is tested by replacing the slot in a scratch clone (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No receipt, closing record, archived file or existing
test is changed. No episode was run or rescored and no provider was called. No
registered point, interval, decision or status changes. Numbers are not
repeated here; they are in the generated file named below. The two generated
files that carry the number of the last decision are not rebuilt in this lane;
the integration renumbers the wave's entries (D067) and rebuilds them.

What it answers. The independent verifier of the wave-10 head found (B1) that
`results/ci/skip_profile/README.md` renders the receipts of the slot, that the
closing commit which replaced the slot left it stale, that two tests of
`tests/test_skip_profile.py` fail at the pushed head, and that
`closure-fixedpoint-check`, `closure-verify` and `release-order` all pass
there. Its third non-blocking note says the closing order has no step that
runs the suite at the final head. This entry is about that note. It does not
repair the file of B1.

The inference that failed. A receipt names the tree without `results/ci/`
(D080). The closing commits change only `results/ci/`, so the order reads the
full-tier result of the receipt commit as the result of the final head. That
holds for a test that reads nothing under `results/ci/` and for no other.

What is added.

- `scripts/slot_guard.py reach`: a test file is in the tier when its source,
  or a program it names (an import, a `*.py` file name, a make target beside
  the word `make`), names `results/ci/`, followed transitively; or when a
  committed probe record saw it open a file there.
- `make slot-tier` (`scripts/slot_guard.py tier`): pytest on the tier at the
  working tree. It exits with pytest's code and writes nothing in the tree,
  because `RELEASE_CLOSURE.json` names the hash of every other file under
  `results/ci/` and a file written after it would make it about another tree.
- `results/ci/closure_runbook.py`: `VERIFY` ends with `make slot-tier`, so
  `make closure-verify` fails at a head where a test of the tier is red. No
  step of the order is added, removed or reordered, and no step's "done"
  changes.
- `scripts/slot_guard.py experiment --commit X --slot-from Y`: two scratch
  clones of X, the slot files of Y committed into one of them, and every
  `*check*` make target whose program reaches `results/ci/` run in both.
- `scripts/slot_guard.py probe FILE...`: each test file alone, with an audit
  hook in the pytest process and in each Python child that lists the files
  opened under `results/ci/`.
- `make slot-guard-check` (also `tests/test_slot_guard.py`): fails when the
  tier is not in `VERIFY`, when a gate an experiment found to depend on the
  slot is reached by no test of the tier, when a record is misnamed or about
  no commit, or when `results/ci/slot_guard/README.md` is not the rendering of
  the records. It reads neither HEAD nor the slot, and each record is about
  the commits it names, so a closing commit cannot make this lane's own
  rendering stale. A test holds that.

What was observed, in `results/ci/slot_guard/README.md` (generated).

- Experiment: the slot of the wave-10 pushed head put into the wave-10 receipt
  commit. The contents outside `results/ci/` are equal. `skip-profile-check`
  passes with the slot of the commit and fails after the replacement, with a
  message that names that rendering; one test file of the tier reaches it. The
  receipt checks fail with the commit's own slot and pass after (the slot of
  the commit is about the commit before it, by construction of the order);
  `release-closure-check` fails in both, the commit not being a closed head.
  The other gates run pass in both. Two targets were not run (their recipe
  needs a make variable); the record says which.
- Probe: of the test files outside the static tier that were probed, one
  opened files under `results/ci/`, the slot among them:
  `tests/test_release_gate.py`, whose privacy scan reads every tracked file.
  No chain of names shows that. The record puts it in the tier. This is a
  negative result about the static rule and stays visible in the rendering.
- At this lane's head `make slot-tier` restricted to
  `tests/test_skip_profile.py` exits non-zero on the two tests of B1. The
  guard is red where the verifier's finding stands. That is the intended
  reading, not a defect of this lane, and it is not a validation run.

What this entry does not say, and its limits.

- No final-head green run was made or is claimed. The lane ran
  `tests/test_slot_guard.py`, the experiment, the probe of the files the
  record lists, lint on the files touched, and the gates that read the files
  it adds; it ran no full suite and no `make validate`.
- B1 stands until the rendering of D158 is made independent of the slot or is
  rendered again inside the closing order before the closing record; with
  this entry, `make closure-verify` says so instead of passing.
- The static rule is a text rule. The test files outside the tier that reach
  a program which walks a tree are listed in the experiment record and were
  not all probed; the files not probed are not decided.
- The probe sees Python processes only. It was run with an interpreter that
  lacks one dependency of two of the probed files; their pytest exit codes
  are in the record and those two files are not decided by it.
- The experiment replaces the five slot files only, and reads a gate by its
  exit code. A gate that passes in both clones is shown independent of this
  replacement, not of every slot.
- `make closure-fixedpoint-check` does not run the tier; `make closure-verify`
  does. A closing run that is read by the former alone is not guarded.
- The hosted jobs still run on the pushed contents before the slot is
  replaced; no hosted job runs the tier at the final head.

Reversal clause: delete `scripts/slot_guard.py`, `tests/test_slot_guard.py`,
`results/ci/slot_guard/` and the three `slot-*` targets of the `Makefile`,
remove `["make", "slot-tier"]` and its comment from `VERIFY` in
`results/ci/closure_runbook.py`, and restore the two lines that describe
`closure-verify` in the `Makefile` and `docs/RELEASE_ORDERING.md`. Nothing
else reads them. If an experiment or probe record is found not to hold on a
later run of the same commits, the record stays in history and a dated entry
says which of the two is wrong.

## D168 (wave-11 lane `final-head-fulltier-evidence-design`) — POST HOC: the test tier of a commit is known only from a run that names that commit; `closure-verify` asks for one at HEAD; the wave-10 pushed head `4a2db80b6` ran red and is pinned as red, to be stored as red when wave 10 is archived; a wave's pushed head is green or red in the files, never neither and never both (2026-12-03)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, not `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md` or
`PRE-REGISTRATION.md`, and no sealed result input. No step is added to or
removed from a tier of `scripts/ci_validate.py`. No receipt, closing record,
archive entry or stored final-head run is rewritten. No number in the paper
or the README changes.

**What was found.** The wave-10 independent verifier (finding B1) reported
that the pushed head of `hillclimb/w10-integrated-malha`, `4a2db80b6`, fails
its own test suite and its hosted run, while `closure-fixedpoint-check`,
`closure-verify` and `release-order` pass there. This lane read the run
through the GitHub REST API and confirms it: the run of that commit is
completed with conclusion failure in both jobs; both jobs uploaded a receipt
that names `4a2db80b6` as the commit it was run on, and in both the `test`
step did not pass. The run is red. The figures are not typed here: `make
final-head-tests-dry-run FINAL_HEAD_WAVE=w10` prints them from the API, and
`results/ci/final_head_tests/w10/FINAL_HEAD_TESTS.md` will hold them once
the integration stores the run.

**Why every gate said yes.** A receipt holds a hash of the tracked tree
without `results/ci/` (D080), because receipts are committed after the run
they record. The D107 order runs the receipts on one commit and then adds
commits that change `results/ci/` only; every closing gate compares the
hash, and the hash of the last commit equals that of the receipt commit.
The test suite, however, reads files under `results/ci/`. The closing
commits replaced the slot receipts, a rendering under `results/ci/` that a
test holds to the slot went stale, and the suite failed on a commit whose
receipts were green. Equal contents outside `results/ci/` do not carry a
test result from one commit to another. No step of the order ran the suite
at the last commit. D145 and D157 store the hosted run of the pushed head,
but one wave later and only when it is green: a red pushed head could not
be archived as green, and could not be archived at all, so wave 11 could
not have reused the slot.

**The rule.** The test tier of a commit is known from a run whose record
names that commit, and from nothing else. `results/ci/final_head_tests.py`
holds it in three places.

1. *Before a head is called closed.* `make final-head-tests-run` refuses a
   tree that differs from HEAD in any path, `results/ci/` and untracked
   files included, runs the command of the `test` step (`uv run pytest`
   with a JUnit report) and appends what happened to
   `<git dir>/final-head-tests/<commit>.jsonl`: commit, tree, command, exit
   code, counts, the names of failing tests, whether the run changed the
   tree. `make final-head-tests-observe` appends the same kind of row from
   the hosted run of HEAD and the receipts its jobs uploaded. `make
   final-head-tests-gate` reads only and exits 0 when the last full row of
   exactly HEAD is green, the tree is still HEAD, and the run collected the
   number of tests the slot receipts about these contents collected. A run
   of a selection or of another command is recorded and never read by the
   gate. The gate is added to the gates of `make closure-verify`
   (`results/ci/closure_runbook.py`, `VERIFY`), so `closure-verify` no
   longer passes at a head with no green run of the suite on that head. The
   rows are in no tree: a row about a commit cannot be in that commit, and
   a later commit is another head. What a later reader holds is the hosted
   run of the pushed head, stored at the archive (D145, or point 2).
2. *At the archive, when the pushed head ran red.* `RED_FINAL_HEADS` in the
   script pins the branch, the commit, the run id and the entry that says
   so. `make final-head-tests FINAL_HEAD_WAVE=<wave>` reads the run once
   and stores it, all or nothing, under `results/ci/final_head_tests/<wave>/`
   with the file names D145 uses, so `results/ci/receipt_index.py` reads a
   byte copy in the archive directory and renders the run as `not_green`.
   It refuses a run of another commit, branch or workflow file, a run that
   has not ended, a moved branch, a succeeded job without its receipt,
   bytes that are not the digest the API gives, a receipt that names
   another commit or tier or other contents, and a green run (D145 stores
   those). `FINAL_HEAD_TESTS.md` is rendered from the stored files and git
   and shows the red receipts of the commit beside the green slot receipts
   of the earlier commit.
3. *For every archived wave from wave 8 on.* `make final-head-tests-check`
   (also the second command of `make ci-final-head-check`, so inside the
   existing last step of the `extended` tier and in both hosted jobs) gives
   the wave one of two states and fails on anything else: `green`, stored
   by D145 with receipts that name the pinned commit itself and record no
   failing test; or `red`, stored by this script and named, with its commit
   and the word red, in the decision entry typed beside the pin. A wave in
   both tables fails. A red pin not yet stored is `pending` while the wave
   is open (exit 0; `STRICT=1` fails) and a failure once it is archived.
   The pin must be the integrated head of the archive table and of
   `results/provenance/frozen_bases.json`, and the archive copies must be
   the stored bytes.

**What this changes in D157, stated openly.** D157 says an archived wave
from wave 8 on without a pin in `results/ci/final_head_evidence.py` fails.
`coverage_problems` there now also accepts a pin in `RED_FINAL_HEADS`. This
does not let a red head pass as green: the red pin is checked by the second
command of the same make target, which fails unless the run is stored as
red and disclosed here. It lets wave 10 be archived as what it is.

**Wave 10.** `RED_FINAL_HEADS["w10"]` pins `4a2db80b694dd805957937721182a8b0f09c7719`
on `hillclimb/w10-integrated-malha` and run 47002995860, disclosed in this
entry. Nothing is stored by this lane: the integration that archives wave
10 makes the one observation. In this tree the check prints wave 10 as
`pending`. The slot receipts and `results/ci/W10_CLOSING.md` at that commit
are not changed and remain true of the commit they name, `c51f9cbf8`; they
were never a run of `4a2db80b6`.

**Order for the integration.** After the last commit of the D107 order:
`make final-head-tests-run` (the whole suite, once, on the closed head),
then `make closure-verify`. After the push and the hosted run: `make
final-head-tests-observe`. If a run at the last commit is red, the head is
not closed: repair, and walk the order again. When wave 10 is archived:
`make final-head-tests-dry-run FINAL_HEAD_WAVE=w10`, `make final-head-tests
FINAL_HEAD_WAVE=w10`, commit `results/ci/final_head_tests/w10/`, copy
`final_push_observation.json` and `final_push/` byte for byte into
`results/ci/w10/`, then `make ci-final-head-check`.

**What was checked in the lane, and what was not.**
`tests/test_final_head_tests.py` runs the gate in scratch repositories
(no run, green, red, exit 0 with a failure, nothing collected, no report, a
run that changes the tree, a selection, another command, a commit that
changes `results/ci/` only, another number collected than the slot) and
replays the committed wave-8 observation and receipts through the store,
as they are (green: refused) and with a failing test written into them
(red: stored), and once per way of not being a run of the pinned commit,
each with nothing written. The real wave-10 run was read with `fetch
--dry-run` and judged red, and was stored into a scratch directory outside
the tree to read the rendering; no file of it is committed. Not run in the
lane, by the rule of the worker phase: the whole test suite, `make
validate`, any tier of `scripts/ci_validate.py`, `make
final-head-tests-run` on this tree, and the D107 order. Not done: the stale
rendering behind B1 is not repaired here; `results/ci/receipt_index.py`
still words a stored final-push observation as "a second run on the same
contents", which is short of the truth for a red one; no static rule says
which tests read the slot.

The number of this entry appears in `results/ci/final_head_tests.py`
(`disclosed_in` and comments), `results/ci/final_head_evidence.py`,
`results/ci/closure_runbook.py`, the `Makefile`, `docs/CI-COVERAGE.md` and
`tests/test_final_head_tests.py`; an integration that renumbers it changes
those with it.

Reversal clause: to withdraw the gate of `closure-verify`, remove the last
element of `VERIFY` in `results/ci/closure_runbook.py`; the gates are then
those of D133. To withdraw the red store, remove the second command of
`ci-final-head-check` in the `Makefile`, the `red` argument of
`coverage_problems` in `results/ci/final_head_evidence.py`, and
`results/ci/final_head_tests.py` with its test; an archived wave without a
green stored run then fails again as under D157, and wave 10 cannot be
archived until a green run of its pushed head exists, which cannot happen
for `4a2db80b6`. Files stored under `results/ci/final_head_tests/` are
observations and are not deleted by a reversal. Every reversal is under
`results/ci/`, `tests/`, `docs/` or the `Makefile`; one outside
`results/ci/` restarts the D107 order.

## D169 (wave-11 lane `closure-stopped-calls-ledger-hardening`) — POST HOC: the closing ledger is held to its own history, failed evidence to the bytes its row names, and a call that is killed becomes a row written by the next call; each way a stop could be taken back or never written is reproduced in a scratch repository; the wave-9 and wave-10 ledgers and outcomes are not touched (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. No receipt was
run, fetched or committed, no closing run was made, and this entry does not
say that any head is closed.

- **Why.** D155 made a refusal inside a walk a ledger row and listed what
  stayed open. This lane attacked the row itself: whether a stop, a failed
  command or a superseded receipt, once written, can be taken back so that
  `make closure-fixedpoint-check` passes on a head whose outcome file says
  nothing of it, and whether a call can stop without writing anything. These
  ways were found in scratch repositories with the script as D155 left it.
  - A commit made by hand that removes the `call_stopped` row and chains the
    remaining rows again. The reader compares the file with the commit under
    it only, so after that commit the ledger read as whole; the walk closed,
    the check passed, and the outcome named no stop.
  - A commit that deletes, or replaces, the failed-evidence copy a
    `step_failed` row names. Nothing read the copy.
  - A call that is killed inside a step, or dies of something that is
    neither a refusal nor a block. It printed and wrote nothing, and the
    next call closed the walk.
  - A receipt replaced in the slot after `receipts_closed`. The ledger got a
    second such row and the outcome rendered the last one only.
- **What changes.** `results/ci/closure_fixedpoint.py` only;
  `closure_runbook.py` and `closing_record.py` are not changed, and no check
  is relaxed.
  - *The ledger and its history.* The `ledger` step also requires that every
    version of the ledger in the history of HEAD is a prefix of the committed
    one, and counts a commit that removed the file. It is a refuse-only step:
    nothing runs and nothing is written on such a head.
  - *Failed evidence.* Every copy a `step_failed` row names is committed,
    under the directory of its walk and step, with the SHA-256 the row names.
  - *Rows.* A row whose event the script does not write, and a `step_failed`
    or `receipts_closed` row without its fields, breaks the ledger.
  - *A call that does not end.* A writing call notes the step it is about to
    act on in a file in the git common directory and removes it at each exit
    it makes itself. The next writing call that finds the file writes one
    `call_stopped` row of a new kind, `interrupted`, before anything else,
    and commits the ledger, a row the dead call appended and did not commit
    included.
  - *A state that cannot be read.* A refusal raised while the state is read
    after a step of the same call ran is a `call_stopped` row at
    `state_read`.
  - *Receipt sets.* An outcome rendered from more than one `receipts_closed`
    row lists each superseded row and the SHA-256 each replaced file had.
- **A change of meaning, stated.** A head whose history holds a ledger
  version that is not a prefix of the present one was a fixed point under
  D155 and is not one now. The committed wave-9 and wave-10 ledgers pass the
  new checks in this clone, and both committed outcome files are byte for
  byte the rendering of their ledgers under the changed script (each holds
  one `receipts_closed` row and no `interrupted` row); a test holds this.
  The ledger schema string is not changed: a ledger written before this
  entry is read as it was, and a ledger with an `interrupted` row is refused
  by the script as D155 left it.
- **What is still not a row, by choice.** As in D155: a stop before a walk
  is entered, and a blocked call. A call that dies before any walk is open
  in the ledger is said by the next call and is not a row. The same
  interruption on the same contents is one row, as for any stop.
- **Evidence, and its limit.** `tests/test_closure_fixedpoint_stopped_calls.py`.
  The dropped row, the killed call and the replaced receipt are each run
  first with the repair switched off and asserted to end in a passing check
  with nothing said, then shown refused or recorded; the removed evidence is
  shown unread with its check off and refused with it on. The kill is a
  `SIGKILL` of a second process inside a stand-in command; a call that dies
  between a row and its commit is a raised interrupt. Controls: an edited
  reason, a deleted and restarted ledger, malformed rows, a dead call
  before any walk, a note of another wave, an unreadable note, a push that
  exits zero and leaves origin short of HEAD. Every command of the order is
  a stand-in. The two existing test files of the script were run unchanged
  and pass. The full suite was not run in this lane; the integration runs
  it. No closing run was made with the changed script.
- **What stays open.** The note of a dead call is outside the tree: removed
  by hand, the trace is gone, and a clone made after the kill never had it.
  A history rewritten before it was pushed is seen by the lease only, which
  `release` drops. The history is read as far as the clone holds it. A call
  that dies inside `pushed_head_entry` after the registry was written leaves
  that file uncommitted; the row says so and a person commits or restores
  it. A second session that is refused the lease still leaves no trace.
  This lane does not touch the blocking finding of the wave-10 verifier
  report (the stale skip-profile rendering after `commit_receipts`); it is
  another lane's. Editing `results/ci/closure_fixedpoint.py` makes the
  wave-10 step-5 record be about another tree at this lane's head, as any
  change under `results/ci/` does; the integration walks the order again.

Reversal clause: revert the commits of this lane. The `ledger` step then
reads the commit under the file only, failed evidence is read by nothing, a
killed call leaves no row, and an outcome shows the last receipt set alone.
A ledger that already holds an `interrupted` row is then refused as
malformed by the older script, and an outcome with an `Earlier receipt sets`
section is no longer the rendering; both are rendered or walked again. The
reversal touches `tests/`, `docs/` and the Makefile, which are source, and
restarts the D107 order.

## D170 (wave-11 lane `decision-ordering-metadata-consistency`) — POST HOC: D163 is dated a day after D164 and D165 below it; the commits show one date typed a day ahead of the commit that carries it, followed by two dates that agree with theirs; no entry is edited; the numbers and dates of every heading at the wave-10 head are read against the log and the commits and recorded; a new entry dated before the latest date above it, or after the day of the commit that writes its heading, now fails a gate instead of printing a note (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No entry of this log above this one is changed by a
byte, D163, D164 and D165 included (`make append-only-gate`, D135, and the
length and hash this entry's gate holds). No episode was run or rescored,
no provider was called, and no registered number, interval, decision or
status changes. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. No count is repeated here: the findings, their
commits and their times are in `results/provenance/decision_metadata.json`,
rendered in `docs/DECISION_METADATA.md`.

- **What the wave-10 verifier saw.** Its report on `4a2db80b6` notes, under
  "Decisions", that D163 is dated one day after D164 and D165, that the
  append-only gate prints a note, and that D165 says so. It is not a
  blocking finding. D165 states the fact and not the cause.
- **What the commits say.** `scripts/decision_metadata.py` reads the log at
  the wave-10 integrated head and asks `git blame` for the commit that last
  wrote each heading line, and `git log -S` for the oldest commit that
  holds a heading's text without its number. For D163 the heading was first
  carried by the lane's commit `d3f5fc358ba1` and written again, renumbered
  by the D067 rule, by the preparation commit `7256ab8f0760`. Both commits
  were made on 2026-12-02 in UTC; the heading says 2026-12-03. D163 is the
  only entry of the log, in any wave, dated after the day of the commit
  that last wrote its heading. D164 and D165 are dated the UTC day of the
  commits that first carried them and of the commits that last wrote them.
- **So the inversion is one date, not two, and not a numbering fault.** The
  numbers are the ones D067 gives: merge order, the lane of D163 ninth, the
  lane of D164 tenth, the integration's own entry last. The dates of D164
  and D165 are right by their commits. D163's date is a day ahead of every
  commit that carries it, so the two entries after it read as going back in
  time. Why the lane typed that day is not in the tree: no other file of
  the lane states it, the lane's commits are of the day before, and this
  entry does not guess. What is in the tree is why nothing stopped it: a
  heading's date is typed by hand, D135 requires that it be there and
  compares it only with the dates above it, as a note; nothing compared it
  with a commit, in the lane or at the merge.
- **A second, older inversion, found by reading the whole log.** D125
  (wave 7) is dated a day before the three entries above it. The cause is
  the other one: its date is not after its commits (it is the day before
  the commit that first carried it, which the rule below permits), and its
  lane was merged after lanes dated a day later. D067 orders by merge and
  no rule ordered the merges by date. The record lists it beside D164 and
  D165.
- **The record also lists what is old and known.** Some early `##`
  headings carry no date and some early numbers head two sections each;
  `tests/test_append_only_gate.py` has said so since D135. They are
  findings of the record, not faults this entry discovers.
- **Nothing is rewritten.** D163 keeps its heading. Its date is to be read
  as typed a day ahead; the days of its commits are in the record. Because
  the latest date is carried down the log, D163's date is the one a new
  entry is held to, and this entry is dated on it or after it.
- **The rule from here on.** The date of an entry is the UTC day of the
  commit that writes its heading, or an earlier day that is not before the
  latest date above it. `make decision-metadata-gate` fails a new entry
  that is (a) dated before the latest date of any entry above it, (b) dated
  after the UTC day of the commit that last wrote its heading, or after
  today's UTC day while the heading is uncommitted, (c) dated with
  something that is not a day of the calendar, or without a date, or (d)
  not numbered on. (c) for an absent date and (d) repeat D135 so that the
  gate stands alone. It also fails when the log no longer begins with the
  bytes the record was made of, when a finding of the record is not in the
  log, when the log shows a finding above the recorded length that the
  record lacks, and when history cannot be read; none of these is a skip.
  `make frozen-gate` runs it after the append-only gate, with `make
  decision-metadata-check`, which rebuilds the record from the pinned
  commit and compares bytes; so every tier that runs the frozen gate runs
  both, and the hosted step table is unchanged. D135's gate is not edited
  and still prints its note.
- **For the integration, and it binds this wave's.** D067 stands: entries
  are numbered in merge order. What is added is that the merge order is
  chosen so the dates do not decrease: `make decision-merge-order
  REFS="<lane ref> ..."` prints the lanes by the date of what each adds and
  names a lane that no order can place. The integration's own entry is
  dated the UTC day of its commit. A lane's entry that the gate refuses
  (dated before D163's date, or after its own commit) gets its date set on
  the preparation commit that renumbers it, which D135 allows for a wave's
  own entries before its head is a listed base, and the integration entry
  says which and from what. The other lanes of this wave were written
  without this gate, so that case may arise at this integration.
- **What is renumbered with this entry.** The script's docstring, the
  help text of the four Makefile targets, the docstring of the test file
  and this heading state the number. The record and its rendering state no
  entry number of this lane and name the lane instead, so renumbering does
  not move their bytes; they are about the pinned commit and no later
  entry makes them stale.
- **Limits.** (1) The gate compares with the commit that last wrote the
  heading. After a renumbering that is the preparation commit, so a lane's
  date that was ahead of the lane's own commit and is not ahead of the
  preparation commit passes at the merge; the lane's own run of the gate is
  where that case fails. (2) A commit's time is the clock of the machine
  that made it; the gate cannot tell a true date from a plausible one.
  (3) The record is of the wave-10 head. Entries below it are held by the
  gate and are in no record until a later decision pins a later commit.
  (4) The decision-range macro of the paper and the tag statement name the
  last entry; they were rebuilt by `scripts/provenance_consistency.py
  build` and the PDFs were not, as with every lane's entry. The release
  and Hugging Face indexes do not list the new files until they are rebuilt
  in the D107 order.
- **Checks run in the lane.** `tests/test_decision_metadata.py`,
  `tests/test_append_only_gate.py`, the three commands of the script, the
  append-only gate, and `ruff` on the two new files. No full suite, no
  `make validate`, no fresh-clone receipt: those are the integration's.

Reversal clause: remove the two `decision_metadata.py` lines from the
`frozen-gate` recipe to return to D135's note; the record and the audit
stay readable. To withdraw the lane, delete `scripts/decision_metadata.py`,
`tests/test_decision_metadata.py`, `results/provenance/decision_metadata.json`,
`docs/DECISION_METADATA.md` and the four Makefile targets; no other file
reads them. To pin the record to a later head, change `AS_OF_COMMIT` and
`AS_OF_REF` in the script in a dated entry and run `make decision-metadata`;
the findings of the earlier record must all reappear. This entry is not
deleted and its number is not reused.

## D171 (wave-11 lane `w6-w7-release-record-reconciliation`) — POST HOC: one ledger says, wave by wave and from git, whether a closing record exists, whether the commit pushed as the wave's head holds it, and which commit first held it; wave 6 keeps no record; the wave-7 and wave-4 records exist and are not on their wave branches; what could be done about a branch is a list of choices for the owner, none taken; a sentence that sends the reader to a record the tree does not hold fails a check (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. No branch other than this lane's was pushed, no branch was moved,
and no closing record, receipt or hosted-run observation was written for
any wave. Nothing under `results/ci/` changes. No count is repeated here;
the counts are in `results/audit/release_records/LEDGER.md`.

- **Why.** The wave-10 verifier's report keeps these items under "open by
  design": the wave-7 record is not on the wave-7 branch, and wave 6 has no
  closing record. Both are true and both are stated, each in its own place
  (D130, D134, D141, `results/ci/README.md`, the wave-7 record itself). No
  file put the question to git for every wave at once: was a record in the
  tree of the commit that was pushed; if not, which commit first held it,
  and is that commit on the wave's branch; which remote branch holds it.
  The blocking finding of that report (B1, the stale rendering under
  `results/ci/skip_profile/`) is not this lane's and is not touched here.
- **What is added.** `scripts/release_record_ledger.py` and its
  outputs, `results/audit/release_records/LEDGER.json` and `LEDGER.md`.
  The typed values are the branch name and pushed head of each integrated
  wave before the one this lane branched from; each head is held to
  `results/ci/INDEX.json` where the index lists the wave and to a stored
  reading of the remote. Every other value is recomputed from git by
  `make release-records-check`, which is offline.
- **The remote was read once.** `make release-records-observe` ran
  `git ls-remote` and wrote
  `results/audit/release_records/remote_branch_survey.json`: each hillclimb
  branch of the waves up to the tenth, its head, and the closing records
  the tree of that head holds, by blob id; and the tags. Nothing was
  written to the remote. The check recomputes the records of every listed
  head the clone holds and says how many it could not; in a clone of one
  branch the lane heads that were never merged are among those.
- **Wave 6.** The ledger gives the status `no_record_exists`:
  `results/ci/W6_CLOSING.md` is absent at the pushed head, absent in this
  tree, in no commit of this history and on no branch of the reading. The
  ledger adds nothing to that wave. The only choice it lists for the owner
  is to keep it so, and a decision file that chooses a record or a receipt
  written afterwards, or a rewritten branch, is refused whoever signs it.
- **Wave 7.** The status is `record_exists_not_on_wave_branch`. The record
  is real: the ledger names the commit that first held it, which descends
  from the pushed head and is not on the wave branch, and a run of commits
  that change `results/ci/` only from the pushed head to a commit holding
  the record as this tree holds it. The wave-7 branch was never moved to
  that commit, so a reader of that branch alone is sent by its integration
  report to a file the branch does not have. The ledger lists the files of
  the pushed head that do so.
- **Wave 4, found by the same computation.** The wave-4 record is in the
  same position: written after the push, on a commit that descends from
  the pushed head, not on the wave-4 branch. No earlier entry says so. Its
  state in the index (`not_closed_receipt_absent`) is unchanged.
- **Waves 1 to 3.** Status `before_closing_records`: the pushed heads have
  no closing-record script and no record was ever written. They are listed
  so that their absence from `results/ci/README.md` is not read as a close.
- **Choices for the owner, none taken.** For waves 4 and 7 the ledger
  lists these: leave the branch where it was pushed, or move it forward,
  without force, to the existing commit named there. For the latter it
  prints the command, which no script runs, and what would follow: a
  hosted run of a commit no file records, and files that keep pinning the
  pushed head by commit id. A decision is one hand-written file,
  `results/audit/release_records/OWNER_DECISION.json`, which does not
  exist. The check holds such a file to the listed choices and to a heading
  of this log, and fails when the stored reading shows a wave branch away
  from its pushed head without a decision naming that commit.
- **No close is implied in prose.** The check reads every prose line of
  the tree that names a closing record the tree does not hold. The line or
  the one after it must say the record is absent. Some old sentences do
  not (in D120 and in `docs/W6_INTEGRATION_REPORT.md`); those files
  are not edited, so the lines are pinned by hash, and each needs a later
  line of the same file that names the record and says it is absent. A new
  sentence of that kind fails. The rule reads words, not meaning: a
  sentence can use one of the words and still mislead.
- **What this does not show.** It does not close wave 6 and cannot. It
  does not show that any hosted run of an old head was green; it reads
  none. The reading of the remote is of one moment and is not repeated by
  the check. The ledger stops before the open wave. This is one worker's
  build with its own focused test file (`tests/test_release_record_ledger.py`)
  and the lint of the new files; the full suite, the closing order and
  the rebuilds were not run. The check is a Makefile target and a test, not
  a step of a receipt tier. Every layer of the D107 order is stale on this
  branch by construction until the integration walks it.

Reversal clause: delete `scripts/release_record_ledger.py`,
`tests/test_release_record_ledger.py`, the directory
`results/audit/release_records/` and the `release-records` targets of
the Makefile; nothing else reads them. If the owner decides for a wave, the
decision is a new entry and the file named above, and the ledger is rebuilt
(`make release-records`); if a wave branch is moved, `make
release-records-observe` is run again after the push. A renumbering of this
entry changes the constant `DECISION` in the script and its outputs, which
are then rebuilt. Every reversal outside `results/ci/` restarts the D107
order.

## D172 (wave-11 lane `fp-blind-adjudication-power-design`) — POST HOC: what the false-positive audit sample can show is computed before any verdict; the adjudicator gets a sheet whose order and sides are functions of the lock, with an import that can run without writing and a sealed trail; a rater's return can be read without placing it; the owner's next step is read from the files; still no human verdict (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no sealed result input and no earlier entry of this file. No
file of `fp_protocol.INSTRUMENT_FILES`, no issued file and no file of D163
is edited, so the D116 pin and protocol hash are the ones committed (a test
asserts it). No episode was run or rescored and no reported number changes.
Numbers are not repeated here;
`results/v22/fp_audit/adjudication_design/` holds them.

- **What was open.** The wave-10 verifier's blocking finding is about the
  skip-profile page and is not this lane's. It lists "no human FP verdict"
  as open by design. D163 left four things unasked: what the sample of D064
  can show whatever a person finds; that the worksheet of D082 shows the
  third person which rater gave which code, in the order of the issued
  sheet; that a return can only be tried by importing it; and that the
  owner's packet is a page to read, not something that says where the
  review stands. This entry writes those. It does not close the open item
  and cannot.
- **New script, `scripts/fp_adjudication_design.py`**, and its directory.
  1. *Design reading* (`POWER_DESIGN.json`, `.md`). From the strata of
     `fp_audit.json` alone, under the scenario of one share of defensible
     false positives in every stratum of a cell: every sample the design can
     draw is enumerated with its probability, giving the standard deviation
     of the stratum-weighted share, the half-width and the coverage of a
     normal interval built from the variance formula of D064, the largest
     distance between the A2 bounds of D163's plan, a normal-approximation
     table for two cells compared, and the exact distribution of a two-code
     kappa on the shared items. For each registered contrast, the committed
     grid of D064 says whether a uniform forgiven share moves the decision.
     Where it does, `build_v22_fp_audit.forgiven_contrasts` is called
     unedited on a finer grid inside the committed bracket, and the reading
     gives, per scenario share, the probability that the audit's interval
     lies wholly on one side.
  2. *Blind adjudication* (`adj-issue`, `adj-audit`, `adj-apply`,
     `adj-seal`, `adj-verify`). The open disagreements across the
     defensible boundary go on a sheet without the raters' ids. Its order
     and, per item, which rater's code is shown first are hash functions of
     the lock, the protocol hash, the pin, the three ids and the scope. The
     coordinator keeps a key that holds sides and no code. The audit
     recomputes sheet, order and sides; two descriptive p values of the one
     draw are printed and gate nothing. The import refuses a changed issued
     cell, a code outside the codebook, a code without notes, a second
     import, an adjudicator other than the one the owner named, a moved
     lock and a broken trail; `--dry-run` says the same and writes nothing.
     It copies only cells the adjudicator filled, never overwrites a
     resolution, runs the reconciliation check of D082 and restores the
     worksheet if that check fails. Its trail is the hash chain of D137
     with its own starting hash, sealed against the closure.
  3. *Return reading* (`import-check`). The import of D163 itself is run
     against a scratch destination that mirrors which files are in place;
     nothing is put under the real one, and the report says so from hashes.
  4. *Owner's next step* (`owner-next`, `OWNER_RUNBOOK.md`,
     `OWNER_PACKET.sh`). The stage is read from the decision file and the
     review's files, with who it waits on and the commands. The script file
     runs every offline check and then the stage; it writes nothing.
  5. *Dry run* (`ADJUDICATION_DRY_RUN.json`, `.md`). All of the above on
     the placeholder pattern of D137 in a temporary directory, with
     controls: a return damaged at the level of bytes, wrong adjudicator
     files and states, sheets arranged by hand with a truthful key, and
     alterations of the sealed trail.
- **What the design reading says, in words.** For three of the four
  registered contrasts no share on the committed grid moves the decision,
  so under the uniform reading the hand audit cannot move them. For the
  fourth there is a band of scenario shares in which the audit as sampled
  is not expected to place the share on either side. The normal interval
  covers less often than its level where a sampled stratum can be
  unanimous. These are unflattering for the audit and are printed.
- **What this is not.** Not a verdict, not a review, not an estimate of any
  share, and not a prediction of what a person finds. Not a step of the
  D116 protocol: `fp_protocol.verify` neither knows nor needs the
  adjudication sheet, and a review resolved on the worksheet of D082 alone
  remains valid. Not a registered analysis: scenarios, level, power and
  grid steps were chosen in this entry, after the registered results were
  known.
- **Limits.** (a) The scenario is one share in every stratum; a share that
  differs by stratum is not read. (b) A decision is read on D064's uniform
  scale; the audit's verdicts are per item, and a contrast with the upheld
  items unpriced is not computed. (c) The interval is this entry's; D064
  prints a standard error per code and no interval for the share. (d) The
  kappa reading is on two codes and exchangeable items; the report's kappa
  is on five codes and a stratified subsample. (e) The sheet hides the
  raters' ids and the issued order; it shows their notes as written, which
  may say who wrote them, and an adjudicator who has seen the raters' files
  is not blinded by it. (f) The draw depends on the adjudicator's id; a
  coordinator who chooses among adjudicators after the lock chooses among
  draws, so the owner names the adjudicator before the lock, and nothing
  enforces the date. (g) A trail rewritten whole with its anchor and the
  closure removed verifies; the dry run records that control as not seen.
  (h) Two byte-level damages of a return are recorded as observed, not as
  refused; the record says which. (i) The stage reading names commands; it
  was run along the dry run's path only, with two raters.
- **Left to the integration.** The decision number; `make validate` and the
  full suite (not run in the lane); the release layers and any writer or
  provenance listing that must name the new directory; wiring of
  `fp-adjudication-design-check` into a gate, if wanted.

Reversal clause: delete `scripts/fp_adjudication_design.py`,
`results/v22/fp_audit/adjudication_design/`,
`tests/test_v22_fp_adjudication_design.py`, the four `Makefile` targets and
the lane report. Nothing else reads them, and the protocol, the pin and
D163's files are as they were. If a review has by then issued an
adjudication sheet, its files under `reconciliation/` stay as a record and
the worksheet of D082 alone carries the resolutions.

## D173 (wave-11 lane `revenue-field-migration-rehearsal`) — POST HOC: each option of the D136 draft is committed in a scratch repository, run through the frozen gate at every state, listed as a base the way the tool allows and taken back; every registered clean world is priced on each migrated tree; listing a migrated head does not make the gate pass; nothing is adopted (2026-12-03)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes. No
patch is applied to the tree. No provider was called. Nothing was tagged,
uploaded, deposited, submitted or opened as a pull request. The number is
the lane's; the integration may renumber it (`DECISION` in
`scripts/revenue_field_migration_rehearsal.py` is the one place the
generated files take it from).

**What was open.** D161 listed what it had not exercised: any stage of the
draft as commits, the frozen base an adoption would have to advance, any
suite on a patched tree, and the default of the mechanism on more than the
one world D136 priced. D136's adoption steps say "advance the frozen base"
and nobody had run the gate on a migrated tree.

**What was done.** `scripts/revenue_field_migration_rehearsal.py` writes
`results/revenue_field_rehearsal/rehearsal.json` and its rendering
`docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md`. Figures are generated and are
not repeated here. The work is done in a scratch repository under
`results/generated/` that borrows this repository's objects, has no remote
and is deleted afterwards.

1. *Commits and the gate.* Each of the options B, W and C is committed
   there as D136 words the adoption (the patches and the draft gate test).
   `scripts/frozen_base.py gate` is run with the patch applied and not
   committed, on the migrated head, after that head is listed with
   `scripts/frozen_base.py advance`, after a revert, after the reverted head
   is listed, after a revert of a listed migrated head, and after the commit
   is dropped. Trees are compared by git tree id. The staged order of D161
   is walked as commits and undone stage by stage.
2. *Every registered clean world.* The clean worlds of the two registered
   designs are emitted with the frozen generator, compared with the
   committed pool manifests by world hash, and priced through `malha eval`
   and the registered runner on the frozen source and on each migrated
   tree, by default on every world and with each flag on the worlds where
   the fields differ. The runner's default rows are compared with the
   committed clean rows.
3. *Focused tests.* Three existing test files and the draft gate test are
   run on each tree and compared test by test.
4. *Identifiers.* Every tracked file is searched for the sha256, the git
   blob id and the git tree ids above each file the draft edits.

**What it found.** The generated document carries the counts; the
conditions it computes are these. The gate fails on every migrated head,
and it still fails after that head is listed as a base, because it
compares the gated paths with every listed base and not only the last. So
step 4 of D136's adoption does not do what it says: an adoption needs the
gate, or its record, to learn of an authorised edit. A revert restores the
starting tree, and the gate passes again only once the reverted head is
itself listed. If the migrated head was listed first, the gate does not
pass after a revert, with or without a further listing; the record is
append-only. Dropping the commit before anything is pushed restores the
start. The staged order gives the direct trees and each stage is undone
alone. Over every registered clean world, option B changes no default
output of either entry point, W changes no default row of the runner, C
changes no default output of `malha eval`, the entry points agree by
default under W and under C, and a flag reproduces the frozen loss of each
entry point under every option. The frozen runner reproduces every
committed clean row compared. The existing focused tests have the same
outcome on every tree. The identifier search finds holders D136 does not
list, among them the closure record of the third registration.

**The resolution.**

1. Nothing is decided and nothing is adopted. The owner decides (D136,
   resolution 1). `migration/revenue_field_draft/OWNER_DECISION.json` does
   not exist and the check fails if it does.
2. D136's adoption step "advance the frozen base" is not sufficient as
   worded. This entry does not edit D136 or its generated package; it
   states the finding beside them. A change to `scripts/frozen_base.py` or
   to the meaning of its record is a change to a gate, is not drafted here,
   and would need its own dated entry by the owner.
3. The lane's reading of D136 (K now, W at the next authorised edit of
   `src/`) is not changed. What changes is its cost: every source option
   needs a gate change as well as the entry, the patches and the rebuilds,
   and the order in which a migrated head is listed decides whether a
   revert can pass the gate again.

**What it does not show.** Which filing's revenue the article means. How
an adopted tree should pass the gate. Scan noise other than clean, arms
that call a provider, the legacy and overlay pools, the v1 tables. The
suite on a migrated tree beyond the files named in the document; `make
validate` was not run on any tree and no hosted run saw a migrated head.
Any rebuild of a file that holds an identifier of an edited file. The
append-only gate, the release and closure order and the Hugging Face
package on a migrated tree. The full suite and `make validate` were not
run in this lane.

**What is added.** `scripts/revenue_field_migration_rehearsal.py`,
`results/revenue_field_rehearsal/rehearsal.json`,
`docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md` (generated),
`tests/test_revenue_field_migration_rehearsal.py`, `make
revenue-field-rehearsal` and `make revenue-field-rehearsal-check`, one
paragraph in `docs/COVERAGE.md` and one in `docs/REPRODUCTION.md`. The
tests type no figure. The script reads the two fields by keys built at run
time, so the D124 reader list does not change; a test holds it to that.
The report records no commit id of the scratch repository, so it does not
depend on the commit it is built at.

**Reversal.** Delete the script, the test,
`results/revenue_field_rehearsal/`, the generated document, the two
Makefile targets and the two prose additions. No other file depends on
them and no registered number moves either way. If a gate state is shown
to be read wrongly, or a world to have been priced on another tree than
the one named, the affected part is withdrawn and rebuilt. If the owner
writes a decision, it is a new dated entry and this one is not edited.

## D174 (wave-11 lane `seed521-rootcause-owner-rehearsal`) — POST HOC: the lineage of seed 521 is read as one ledger with a control per link; `run` of the D162 owner package is executed for the first time, in a scratch clone, beside a guarded `execute`, on the same controls and attacks; the `P_patch` path is walked to an on-disk build and back; `run` does not complete `P_patch` and lets attacks through, which is recorded; nothing is adopted (2026-12-03)

**Status.** Exploratory, post hoc. No verdict of `PRE-REGISTRATION*.md`
changes. Nothing under `src/`, no `taxonomy.json`, `CONTRACTS.md`,
`AGENTS.md`, `PRE-REGISTRATION*.md`, committed result or sealed input is
edited, and no file of D162 is edited: the package and every file it hashes
are byte for byte what they were. No draft is applied to the tree, no owner
file is written, and the owner's choice among the options of D162 stays
open. The number is the lane's; the integration may renumber, and
`scripts/v3x_seed521_owner_rehearsal.py` takes it from one constant.

**What was open.** D162 listed as not rehearsed: `run` on a tree with an
owner file (it had been exercised only as a refusal), and a build of record
of the corrected artifact on disk (part W built the same child in memory).
The causes of the seed-521 failure were spread over several entries (D059/D069, D084,
D099, D110/D121, D122–D124, D152) and no one file read them as a chain.

**What was done.** One script, `scripts/v3x_seed521_owner_rehearsal.py`
(`make seed521-rehearsal`), writes
`results/v3x_seed521/OWNER_REHEARSAL.json`, rendered as
`docs/V3X_SEED521_OWNER_REHEARSAL.md`.

- *L, the ledger.* The committed artifacts from the legacy diagnosis to the
  owner package are read oldest first. Each link is a relation between
  fields of committed files; each has a control, a copy of the files with
  one field changed, on which the link must stop holding. No world is built
  for it and `check` reads it again.
- *E, `run` and `execute`.* In a sparse clone under `results/generated/`,
  a scratch owner file and a scratch dated entry are committed (in the
  clone only; dated in a year no entry of this file carries and signed as
  not the owner). `run` of the D162 script and `execute` of the new one are
  called on the same controls and the same attacks, the clone reset before
  each. An attack is `refused` only on exit 2 with the clone byte for byte
  unchanged.
- *J, the `P_patch` journey.* In the same clone: `execute`, the patched
  script and the protocol committed, `scripts/v3x_adoption.py build` by the
  patched file on disk over both whole designs, the comparison with
  `ADOPTION_POSTANCHOR.json` and with what the D162 package recorded, the
  guards, then `git revert` and the guards again.
- `execute` is `preflight` (pure judgement of facts read from git), the
  step, and a reading of the tree afterwards. Beyond the D162 rule it
  requires: the owner file and the entry committed; the named entry to
  carry, on lines of their own, the option, the package hash and the owner
  file's hash, and for `P_patch` the patch hash, for `G_adopt_gen3` the
  hashes of both generator drafts after the words that authorise the edit
  under `src/`; the patch files to be the ones the package pins;
  `git apply --check` to pass before anything is applied; and a rollback
  that would delete work the drafts do not name, or that comes after a
  commit, to be refused with the way back named.

**What it found.** All figures are in the artifact; this entry types none.

- Every link of the ledger holds and every control stops its link
  (`L_lineage_ledger`). The chain gives two causes and one side finding:
  the frozen generator takes one more draw on the stream shared by all
  injectors than the legacy trees did, which moves the J100 break of seed
  521 to another row (L03); that row is an aggregate and the frozen oracle
  reads analytic rows only (L05); and the false anchor of the adoption
  build is neither, it is the revenue field (L10).
- **`run` cannot complete `P_patch` forward.** It applies the patch and
  then asks the lineage script for the protocol text, which that script
  refuses to give once the file is patched; `run` exits non-zero with the
  script patched and no protocol written
  (`E_run_and_execute.summary.run.controls_that_did_not_go_through`). D162
  did not see this because its rehearsal took the text before applying.
  The `P_patch` forward attacks that `run` "stopped without a refusal" stop
  for this reason, not because a rule caught them.
- **`run` lets attacks through** (`summary.run.attacks_survived`): an owner
  file that names an unrelated existing entry of that entry's date; an
  entry that records another option; a generator adoption with no line
  authorising the edit under `src/`; a generator draft edited after the
  package pinned it; `--rollback` after the commit, which deletes the
  committed protocol and leaves the patched script; and `--rollback` of the
  generator drafts with unrelated uncommitted work under `src/`, which it
  deletes. `execute` refuses every one and leaves the clone as it was
  (`summary.execute`), and completes every control.
- The on-disk build by the patched script equals `ADOPTION_POSTANCHOR.json`
  in every block, carries the verdicts the D162 package recorded for the
  draft child, and moves no verdict of the artifact of record (J3).
- Recorded as it is (J4, J5): that build names the first protocol as its
  protocol and lists the script as changed, and nothing it writes names the
  new protocol; with the path taken the D152 lineage check and the D162
  owner check both refuse, as D162 said the first would. After
  `git revert` every guard passes and `preflight` says go again (J6).

**The resolution.** None of the adoption question. The owner's command is
`execute` (`make seed521-owner-execute OPTION=...`), not `run`; the steps
before it are in `owner.before_it` of the artifact. `run` is left as it is,
since editing it would unpin the D162 package.

**What it does not show.** That the person named in `decided_by` wrote the
file, or that the preconditions attested for `G_adopt_gen3` are met: both
are read as text. `G_adopt_gen3` beyond apply and rollback (no suite, no
noisy scan, no agent, no pool). Anything on mild or noisy scans or any
profile but neutral. `execute` in this tree: there is no owner decision, so
it ran in the clone only. The build in J is not blind; D162 had measured
its outcome in memory, and it confers nothing on seeds 601–660 or 701–730
(D056). The ledger reads committed bytes and rebuilds none of them. The
build ran under the interpreter of a sibling checkout's environment,
read-only, with two workers.

**What is added.** `scripts/v3x_seed521_owner_rehearsal.py`,
`results/v3x_seed521/OWNER_REHEARSAL.json`,
`docs/V3X_SEED521_OWNER_REHEARSAL.md`,
`tests/test_v3x_seed521_owner_rehearsal.py` (types no figure, builds no
world, makes no clone), a section of `docs/V3X_SEED521_ADOPTION.md`, and the
targets `seed521-rehearsal`, `seed521-rehearsal-check`,
`seed521-owner-preflight`, `seed521-owner-execute`. The decision-range macro
of the paper is not regenerated in a lane; until the integration does it,
`make provenance-gate` and the decision-range test report this entry.

**Reversal.** Delete the four files, the section and the four targets; no
other file reads them. The D162 package and its `run` are then again the
only executable, with the defects above. If the integration prefers to
repair `run` itself, that is a rebuild of the D162 package (it hashes its
own script) under a new entry; part E of this artifact then needs a rebuild
and its check C4 is expected to stop holding, which is the intended signal
to retire `execute`.

## D175 (wave-11 lane `adversarial-w10-verifier-residual-audit`) — POST HOC: the wave-10 integrated head read against its verifier's report; the head the closing order produced fails its own suite (B1) and stays recorded as failing; the rendering that failed no longer lists the receipts of the top-level slot; a part of the suite that can be run after the last closing commit is named by a script; no closed head is claimed here (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. No receipt, closing record, ledger row, archived file or replay
record is changed. What was read, what was run and what was not is in
`docs/W11_ADVERSARIAL_AUDIT.md`; no count is repeated here.

- **Why.** The wave-10 verifier's verdict is needs-fix on one finding, B1:
  the pushed head `4a2db80b6` fails two tests of `tests/test_skip_profile.py`
  and its hosted run failed in both jobs, while the receipts, which are of
  the commit two before it, are green. This lane read the head as an
  opponent would, starting from that finding.
- **The diagnosis holds, and what it rests on is wider than one file.**
  Reproduced at the head: `scripts/skip_profile.py --check` reports the
  rendering `results/ci/skip_profile/README.md` as stale and nothing else.
  The rendering of D158 listed every receipt run on the replayed commit,
  those of the top-level slot included. Step `commit_receipts` of the D107
  order replaces the slot after the run the receipts record, so the file
  was stale at the head the order closed. A receipt is about the tree
  without `results/ci/` (D080); that makes the closing commits leave every
  receipt valid, and it does not make them leave every test result valid.
  `docs/W10_INTEGRATION_REPORT.md`, section 4, says the suite at the closed
  head is step 4 of D107. It is the suite at the receipt commit. The report
  is left as written; this entry is the correction.
- **The repair the verifier names is one commit short.** A commit that
  re-renders the file (the first commit of this lane, script unchanged,
  `results/ci/` only) makes `skip-profile-check` pass and leaves
  `make release-order` at CLOSED, and `make release-closure-check` then
  fails: `results/ci/RELEASE_CLOSURE.json` records the digests of the layer
  files and the paths that differ from the source commit, and the rendering
  is one of them. A repair of the wave-10 head under `results/ci/` only is
  therefore the re-rendering followed by step `release_close` again. This
  lane did not run that step (it rebuilds the release from the index commit
  and reads the public remotes; it is the integrator's) and does not claim
  a closed head.
- **Corrected: the committed rendering does not depend on the slot.**
  `scripts/skip_profile.py` renders from the archived receipts only
  (`rendered_receipts`), as `scripts/skip_reconciliation.py` has done since
  D147. The gate still reads the slot when it holds a record against the
  receipts of its commit; only the committed file stops naming it. The file
  at this head is the one `make skip-profile-render` wrote at the wave-10
  head with one sentence added to its header; the rows of the archived
  wave-9 receipts are unchanged and no figure moves. Tests: the rendering
  names no slot receipt, and the gate gives the same answer with the slot
  empty, holding the receipts of the replayed commit (the state the
  rendering was first made in), and holding those of another commit (the
  state after `commit_receipts`), with the old rendering as the control
  that is refused. `docs/CI-COVERAGE.md` said to re-render after the archive
  step; it now says what moves the file and what does not.
- **Added: the part of the suite the closing commits can change.**
  `scripts/final_head_tier.py` (`make final-head-tier-plan`,
  `make final-head-tier`) names, by text, the test files that can read
  `results/ci/` and runs only those. It refuses when a path outside
  `results/ci/` differs from the commit the slot receipts ran at, because
  the whole suite is then owed. It is no receipt and no step of the order:
  wiring it into `results/ci/closure_runbook.py` changes the step list the
  receipts and ledgers are held to, and that belongs to an integration that
  walks the order. Until then it is a command to run after `release_close`
  and before the push. The selection is by text and can miss a path built
  at run time; the hosted run of the pushed head remains the evidence
  (D157), and this lane's reading of that run for its own first commit is
  in the audit note.
- **What stays as it is.** The wave-10 head is not rewritten and its failed
  hosted run is not replaced: a later head can be green, that one was not.
  Under D157 a wave is archived with the stored run of its pushed head and
  `final_head_evidence.py fetch` refuses a run that is not a success, so
  wave 10 cannot be archived on `4a2db80b6`. Which head of wave 10 is
  archived, and whether the order is walked again there or the failure is
  recorded as the wave's outcome, is the integration's decision and is not
  made here. Nothing in the Hugging Face proof, the D150 paragraph, the
  training-count gate, the owner-open list or the tags was found to need a
  change; what was tried against each is in the audit note.

Reversal clause: to withdraw the correction, render from `all_receipts`
again in `check` and `write_rendering` and re-render; the gate then fails
at every closed head whose slot held a replayed commit's receipts before
the walk, as it did at the wave-10 head. To withdraw the tier, delete
`scripts/final_head_tier.py`, its test and its two Makefile targets; no
other file reads it. Every reversal outside `results/ci/` restarts the
D107 order.

## D176 — wave-11 integration: ten lanes merged, entries renumbered, the red run of the pushed wave-10 head stored as red and wave 10 archived with it, the open wave is wave 11, three additions to the closure-verify list kept together, and the closing order walked with the gates of D166, D167 and D168 in force (2026-12-03)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, with the append-only gate of
D135 and the decision-metadata gate of D170). The integration ran no agent
episode and rescored none; no provider was called; no registered point,
interval, decision or status changes. Numbers are not repeated here. Nothing
was tagged, uploaded, deposited, submitted or opened as a pull request. What
was validated on the integrated tree, and what was not, is in
`docs/W11_INTEGRATION_REPORT.md` and in the files under `results/ci/`. This
entry does not say the wave-11 head is closed: that is what
`make closure-fixedpoint-check CLOSURE_WAVE=w11` and
`make closure-verify CLOSURE_WAVE=w11` print at the head you read, and the
outcome of the closing run is in `results/ci/W11_CLOSING_OUTCOME.md` if that
file is about this head, and nowhere if it is not.

- **What was merged.** As merge commits on `hillclimb/w11-integrated-malha`,
  each from the wave-10 head (`4a2db80b6`), in this order:
  `skip-profile-final-head-repair`, `slot-receipt-general-guard`,
  `final-head-fulltier-evidence-design`,
  `closure-stopped-calls-ledger-hardening`,
  `decision-ordering-metadata-consistency`,
  `w6-w7-release-record-reconciliation`,
  `fp-blind-adjudication-power-design`, `revenue-field-migration-rehearsal`,
  `seed521-rootcause-owner-rehearsal`,
  `adversarial-w10-verifier-residual-audit`.
- **What was not merged.** No lane was rejected. One lane's copy of a
  repair was not taken: `adversarial-w10-verifier-residual-audit` repaired
  `scripts/skip_profile.py` and its rendering independently of
  `skip-profile-final-head-repair`. The script and the rendering in the
  tree are the first lane's (D166); the tests of both lanes are kept, and
  the second lane's tests pass against the first lane's script. The
  decision-range macro and the tag statement were taken from no lane and
  are rebuilt once here.
- **Renumbering.** Every lane appended an entry numbered D166. By the D067
  rule they are numbered in merge order: D166
  (`skip-profile-final-head-repair`, merged first and unchanged), D167
  (`slot-receipt-general-guard`), D168
  (`final-head-fulltier-evidence-design`), D169
  (`closure-stopped-calls-ledger-hardening`), D170
  (`decision-ordering-metadata-consistency`), D171
  (`w6-w7-release-record-reconciliation`), D172
  (`fp-blind-adjudication-power-design`), D173
  (`revenue-field-migration-rehearsal`), D174
  (`seed521-rootcause-owner-rehearsal`), D175
  (`adversarial-w10-verifier-residual-audit`). Each of the nine was
  renumbered on a preparation commit before its merge, in the entry and in
  every file of the lane that states the number; generated files that state
  it were then checked against, or rebuilt by, the lane's own script on the
  merged tree. No entry merged before wave 11 was renumbered. All ten carry
  the date their lanes wrote, which is one date, so no merge order makes a
  date decrease (the gate of D170 on the merged tree).
- **Wave-10 verifier report.** Verdict `needs-fix`, one blocking finding,
  B1: the pushed wave-10 head `4a2db80b6` fails two tests of
  `tests/test_skip_profile.py` and its hosted run is red, because
  `results/ci/skip_profile/README.md` listed the receipts of the top-level
  slot and the closing order replaced them after the rendering was
  committed. Three lanes answer it. D166 takes the slot out of the
  rendering, so no step of the order can move it, and makes the check a
  gate of `make closure-verify`. D167 runs every test that can read
  `results/ci/` on the closed head as a gate. D168 asks for a run of the
  whole suite recorded for exactly HEAD before `make closure-verify`
  passes. Whether the wave-11 head is green is not asserted by this entry;
  it is what those gates and the hosted run of the head show. The wave-10
  head is not repaired and cannot be: it stays a pushed head whose suite
  was red, and the tree says so in the stored run below.
- **The red run of the pushed wave-10 head is stored as red.** D168 pinned
  the run in `RED_FINAL_HEADS` and left the storing to the integration.
  `make final-head-tests-dry-run FINAL_HEAD_WAVE=w10` and then
  `make final-head-tests FINAL_HEAD_WAVE=w10` read it once; the observation
  and both receipts are under `results/ci/final_head_tests/w10/`, and
  `make ci-final-head-check` prints the wave as red, stored and disclosed.
  D157 allowed an archive only with a green run of the pushed head; D168
  relaxes that for a head pinned as red and stored as red, and says so.
- **Wave 10 archived.** By the rules of `results/ci/README.md` for a later
  wave: the files of the slot at the pushed wave-10 head are copied
  unchanged to `results/ci/w10/`, the wave is in `ARCHIVE` of
  `results/ci/receipt_index.py`, and its entry in `WAVES` of
  `results/ci/closing_record.py` is pinned to the commit the receipts were
  run on. `--check --wave w10` re-renders `results/ci/W10_CLOSING.md` byte
  for byte. The stored observation of the pushed head and its two receipts
  are copied to `results/ci/w10/` under the names `observe-final` uses.
  `results/ci/walks/w10.jsonl` and `results/ci/W10_CLOSING_OUTCOME.md` stay
  where they are and are not edited. The record of wave 10 still says what
  it said: the receipts were green on the commit they were run on. That the
  head pushed after them was red is in the stored run and in the index, not
  in an edited record.
- **Three lanes added to one list.** D166, D167 and D168 each added a
  command to `VERIFY` of `results/ci/closure_runbook.py`. The merged list
  holds all three after the earlier gates, in the order
  `skip-profile-check`, `final-head-tests-gate`, `slot-tier`; none was
  dropped and none of the earlier gates moved.
- **Tests adapted, none loosened.** Stated one by one.
  `tests/test_final_head_tests.py` matched `final-head-tests-gate` as the
  closing entry of the list; it is matched as an entry of the list, since
  `slot-tier` follows it. `tests/test_slot_guard.py` asserted that the
  chain by which `tests/test_skip_profile.py` reaches `results/ci/` ends in
  the script; on the merged tree the test file of D166 names the directory
  itself, and the assertion accepts either end. One test of
  `tests/test_final_head_tests.py` replaced the table of red pins by a
  made-up wave alone; with wave 10 archived under a red pin, it keeps the
  tree's pins beside the made-up one. The scratch-repository tests of
  `tests/test_closure_runbook.py`, `tests/test_closure_fixedpoint.py` and
  `tests/test_closure_fixedpoint_refusals.py` that exercise an open wave
  walk wave 11, since wave 10 is archived; no assertion about what an
  archived wave may be is relaxed.
- **One lane failed the privacy gate on its own file.** `make privacy-gate`
  on the merged tree named a made-up mailbox of scratch commits, three
  times, in `tests/test_final_head_tests.py`. It is no person's. It is
  written the way the tree already writes such fixtures, as string pieces,
  with the same value at run time; the gate and its allowlist are unchanged.
- **One lane's skip site was not declared.**
  `tests/test_release_record_ledger.py` (D171) skips as a whole in a
  shallow clone, and `make skip-reconcile-check` refused the site as
  undeclared. It is declared in `SITES` of `scripts/skip_reconciliation.py`
  under the existing cause `history_absent`; no cause was added and the
  check is unchanged.
- **One lane failed the provenance gate on its own file.** The scan of
  D139 for a program that writes a ref named three places in
  `scripts/revenue_field_migration_rehearsal.py` (D173): it points the one
  branch of the scratch repository it has just initialised under a
  temporary directory at this clone's HEAD, names that repository's HEAD as
  a made-up next integrated head so that the frozen-base tool can list it
  there, and deletes those names again. The rehearsal is about exactly
  those names, so the writes were not removed. The three places are
  declared in `DECLARED_SITES` of `scripts/prereg_v3_execution_pack.py`,
  the table the scan was built with for a scratch repository, each with
  what it writes and where; the scan is unchanged, and a ref write
  anywhere else in that file is still refused. The execution pack and the
  certificate hash that script and were rebuilt; the certificate's verdict
  is unchanged.
- **The rehearsal of D174 depends on the name of the branch it is built
  on, and that is stated,** as D165 stated it for D162. The rehearsal
  hashes its script, whose bytes moved with the renumbering, so it had to
  be rebuilt. Built on a branch named as an integrated head, its scratch
  clone carries that name as a ref behind its detached head, the frozen
  gate there reads it as a later integrated head that the record lacks,
  and three steps were recorded as not holding. That build was not
  committed. The rehearsal in the tree was built with the local branch
  under another name for the length of the build, which is the condition
  the lane built it in; the script and the gate are unchanged. The steps
  say what holds in a clone that knows no integrated head beyond the
  record; they do not say the gate passes in every clone.
- **Generated files rebuilt on the merged tree.** The ledger of D171, the
  design files of D172 and the rehearsal report of D173 were rebuilt by
  their targets and came out as the lanes' preparation commits left them;
  the rehearsal of D174 as above; the index, the per-wave labels and the
  skip reconciliation after the archive.
- **Frozen-base record.** `adversarial-w10-verifier-residual-audit`
  appended the wave-10 head as pushed (`scripts/frozen_base.py advance`);
  the record holds it once and the gate passes on the merged tree. The
  frozen paths are identical between the two heads.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs where the macro changed their source, the arXiv
  manifest, then in the D107 order the release indexes, the paper
  preflight, the cross-gzip receipt and the offline proof.
- **The closing order is walked with the wrapper as D169 left it and the
  gates of D166, D167 and D168 in force.** All four were shown in scratch
  repositories or on lane heads only; this is their first use on a real
  integrated head. Every walk, a failed one and a call that stops
  included, is a row of `results/ci/walks/w11.jsonl`, and the outcome is
  rendered from that ledger into `results/ci/W11_CLOSING_OUTCOME.md`. The
  tracked report names the outcome file and types no outcome: the report
  is source, and an edit of it after the receipts restarts the order. After
  the last commit of the order the whole suite is run once at exactly that
  commit (`make final-head-tests-run`), and the hosted run of the pushed
  head is read (`make final-head-tests-observe`); both are rows in the git
  directory of the clone that made them, as D168 designs it, and a tracked
  copy of the hosted run can only be stored by a later commit. If a gate
  fails on the real head, the head is reported as failing; no check is
  edited to pass.
- **`prereg-v3` is not pushed unless the certificate says so.** The
  integration reads `make prereg-v3-certificate-gate` at the merged tree. A
  verdict other than a permitted push means no tag is pushed; the
  integration writes no owner decision, makes no tag and moves none. What
  the gate printed is in `docs/W11_INTEGRATION_REPORT.md`.
- **Not done.** Nothing is on Hugging Face. Nothing was submitted to arXiv
  and no pull request was opened. No human false-positive verdict exists
  (D172 designs the adjudication and gives no verdict). No open frontier
  cell was advanced. The revenue-field choice is not made (D173 rehearses
  each option in a scratch repository; it applies nothing). Seed 521 is not
  adopted (D174 rehearses the owner's step; it executes nothing in this
  tree). Wave 6 has no record, and the wave-7 record is not on the wave-7
  branch (D171 says so from git and decides nothing). The pin of the
  wave-11 pushed head, green or red, is a later commit's.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. Withdrawing D166 alone leaves D175's tests of the
rendering without the script they pass against. To withdraw the archiving of
wave 10, revert the commit that adds `results/ci/w10/` (the open entries are
then waves 10 and 11 again, and the runbook refuses wave 11 until wave 10 is
archived). To withdraw the stored red run, revert the commit that adds
`results/ci/final_head_tests/w10/`; the check of D168 then fails for an
archived wave whose red pin is not stored. To restore the mailbox literal,
join the string pieces; the privacy gate then fails. To withdraw the
declared skip site, delete its row; `make skip-reconcile-check` then
refuses the site. To withdraw the three declared places, delete their
rows; `make provenance-gate` then fails on the script of D173. Every
reversal outside `results/ci/` restarts the D107 order.

## D177 (wave-12 lane `closure-resume-negative-controls`) — POST HOC: a closing walk resumed after a call that was killed inside `local_receipt` names the bytes the dead call left in the slot and keeps them, carries the file of a call killed in another clone, refuses a slot file cut short by name, and the gate of the last commit refuses a test-run row cut short; each is reproduced in a scratch repository; the wave-11 head is not closed here (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. No receipt was
run, fetched or committed, no closing run was made, no row was added to
`results/ci/walks/w11.jsonl`, and this entry does not say that any head is
closed.

- **Why.** The wave-11 verifier report (B1) found the wave-11 head open: the
  D107 order stopped at `local_receipt`, where the integrator's call was
  killed, and the kill is in no ledger row. The fix it names is to resume the
  walk. This lane attacked the call that resumes, in scratch repositories
  with the script as D169 left it, with the call ended by SIGKILL at four
  points of the step.
  - Killed after the receipt and its record were written. The next call
    wrote the `interrupted` row with the paths in a sentence, judged the
    step as holding and closed the head on that receipt. No file said that
    the closing receipt was the one a dead call left.
  - Killed between the receipt and its record. The step did not hold and
    was run again, as it should; the bytes the dead call left were
    overwritten and were named nowhere.
  - Killed with the receipt cut short. Every later call, `plan` and `check`
    included, ended in a traceback of the JSON reader.
  - Killed, and the walk resumed in another clone. The file a dead call
    leaves is in the git directory of its clone; the second clone found
    nothing, closed the walk and rendered an outcome with no stopped call.
  The file of the killed wave-11 call was read where the integrator's clone
  holds it: step `local_receipt`, walk 1, at the pushed head, and that clone
  has no uncommitted path. So the first case in the tests, a call killed
  before any receipt was written, is the wave-11 case, and the fourth is
  what happens if the walk is resumed anywhere else.
- **What changed, under `results/ci/` only.**
  `results/ci/closure_fixedpoint.py`: the `interrupted` row carries
  `left_in_slot`, each receipt, the fresh-clone record and the hosted
  observation that differs from HEAD with its SHA-256 and size, and a byte
  copy is committed under
  `results/ci/walks/<wave>/walk-<n>/interrupted-<step>/` and held by the
  `ledger` step like failed evidence; the outcome says for each file whether
  the receipt set recorded as holding names those bytes or other bytes;
  `--found-journal PATH` carries the file of a dead call from another clone
  into one row marked `carried`, refused unless git holds what the file
  names; a slot file that is not a JSON object is a refusal that names it.
  `results/ci/final_head_tests.py`: `gate` refuses a row file with a line
  that is not a row instead of ending in a traceback, and does not read the
  rows before that line. A row of before this entry has neither new field
  and renders as it did: the wave-9 and wave-10 outcomes are the renderings
  of their ledgers, byte for byte, and the three committed ledgers read
  without a problem.
- **What is not changed.** No check of a receipt is added or relaxed: a
  receipt left by a dead call is judged by the runbook's step, on its bytes,
  as any receipt is. Nothing is restored, reverted or forced by the script.
  `closure_runbook.py`, the Makefile and the gates of `closure-verify` are
  as they were; the flag goes through `CLOSURE_FLAGS`.
- **For the integration.** The first commit of this lane changes
  `results/ci/` only, so it moves no content hash and no source digest and
  can be put under an open walk without opening the next one. The tests, the
  runbook section and this entry are source and belong to the next head.
- **Limits.** Scratch repositories and stand-in commands; no real closing
  run was made with the changed script, and no copy under
  `results/ci/walks/` was ever made by one. A file that nobody carries is
  still no row. A carried file is held to git, not to the process that
  wrote it. A command of the order that outlives the killed call can write
  the slot after the next call has read it.

Reversal clause: revert the commits of this lane. The `interrupted` row then
names paths only, a resume in another clone leaves no row, and a slot file
or a test-run row cut short ends in a traceback. A ledger that already
holds a row with `left_in_slot` or `carried` is still read by the older
script, which ignores both; an outcome rendered with them is then no longer
the rendering and is rendered again. The reversal of the tests, the runbook
section and this entry touches source and restarts the D107 order.
||||||| bdb6ac6ef


## D178 (wave-12 lane `final-head-evidence-atomicity`) — POST HOC: the evidence of a closed head is read as one graph from the objects of the commit; a receipt is evidence of the head only when the commit it names is the head or an ancestor, has the hash the receipt states, and every commit after it changes nothing but the files the closing order writes; the closed heads of waves 8, 9 and 10 hold, wave 5 does not and stays recorded as not holding; `closure-verify` asks for it at HEAD (2026-12-03)

Post-freeze entry, post hoc engineering. No frozen file is edited: nothing
under `src/`, not `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md` or a
`PRE-REGISTRATION` file, and no sealed result input. No step is added to or
removed from a tier of `scripts/ci_validate.py`. No receipt, closing record,
ledger, outcome, archive entry or stored final-head run is rewritten. No
number in the paper or the README changes. The wave-11 head is not closed
by this lane (wave-11 verifier report, B1): that is a resumed walk of the
integrator, not a source change.

**What was attacked.** The D107 order runs the receipts on one commit and
then adds commits, so a closed head always cites evidence of an ancestor.
Every closing gate accepts that through one comparison, the hash of the
tracked tree without `results/ci/` (D080). Reading the gates
(`scripts/ci_validate.py` `receipt_problems`, `scripts/release_ordering.py`,
`results/ci/closure_runbook.py`, `results/ci/closure_fixedpoint.py`) for
what that comparison leaves open:

1. *Which commit.* No gate asked whether the commit a receipt names exists,
   is in the history of the head, or has the contents the receipt's own hash
   field states. A receipt run on another line of history with equal
   contents outside `results/ci/`, and a receipt that names one commit and
   carries the hash of another, are both green and "about the head".
2. *What was committed in between.* `results/ci/` holds programs,
   renderings, archives and records that validation steps and the suite read
   (D166, D167). The hash leaves all of it out. A commit after the receipts
   that changes any of it is invisible to every hash gate. D167 runs the
   tests that can read the directory and D168 asks for a run of the suite at
   the head; neither names the bytes that moved, and the other steps of a
   tier are not run again at the head.
3. *Whether the pieces are about each other.* The fresh-clone record, the
   observation, the ledger row and the step-5 record each name other files
   by hash. Each is held by a different program, at HEAD, from the working
   tree; none reads them together from the objects of a commit.

Each is reproduced in a scratch repository in
`tests/test_evidence_atomicity.py`, with the assertion that the receipts
are green by `receipt_problems` where that is the point.

**The rule.** Evidence run on a commit R is evidence of a head H when R is H
or an ancestor of H, the hash R's receipt states is the hash of R and of H,
and every commit after R up to H has one parent and changes only the
closing writes of the wave: the three receipts, the observation, the
fresh-clone record, the closing record, the outcome, the ledger, failed
evidence of the wave's walks, and the step-5 record with its rendering.
Judged per commit, so a change that is changed back is still a change. Then
the bytes that differ between the tree a step ran on and the head are
exactly the files the order writes, and what reads those is what D167 and
D168 hold. A commit in between that touches any other path means the
receipts are run again.

`results/ci/evidence_atomicity.py` holds it, with ten rules named in the
file (`RULES`), reading git objects of the commit only:

- `run_commit_known`, `run_commit_on_history`,
  `receipt_hash_is_of_its_commit`, `closing_writes_only`: the rule above.
- `fresh_run_binds_local`, `observation_binds_hosted`, `ledger_binds_slot`,
  `closure_names_evidence`, `evidence_present`: the pieces name each other
  by bytes, commit and run. Parts of these repeat, from the objects, what
  `scripts/fresh_clone_receipt.py`, `results/ci/closure_fixedpoint.py` and
  `make release-closure-check` hold at HEAD from the working tree; that the
  observation read the branch at the commit the hosted receipts name, with
  a successful run, was held nowhere.
- `entry_precedes_runs`: the pushed-head entry of the ledger's last walk is
  a strict ancestor of every run commit and has the head's contents, so the
  receipts were run on a commit that carries the entry (D141).

Receipts may name different commits: a row written to the ledger between
the push and the local run moves HEAD and not origin. That is reported
(`distinct_run_commits`) and is not a failure, because each run commit is
held to the rule on its own.

**The graph.** `GRAPH` in the script states which piece depends on which,
how, and who holds the dependency: a rule above or a named function of
another program. `--check` fails on an edge whose holder does not exist, on
a rule that holds no edge, on a cycle, and on a piece that depends on one a
later step of `closure_fixedpoint.ORDER` writes. `make
evidence-atomicity-graph` prints it.

**What the closed heads show.** `results/ci/evidence_atomicity/` (generated;
`make evidence-atomicity-check` renders it again from git) reads every wave
`results/ci/INDEX.json` holds as archived and closed, at its integrated
head. The verdicts and the commits are in that file, not typed here. In
words: the heads of waves 8, 9 and 10 are atomic; wave 5 is `not_atomic` on
`closing_writes_only`, because the commit that added its receipts also
changed `results/ci/closing_record.py` and archived wave 4, which was the
practice before the runbook (D133); wave 7 is `not_read`, because it was
closed after the fact and the slot at its integrated head is not its own.
The wave-5 state is recorded and nothing is repaired: its receipts and its
record are history. The wave-10 head being atomic and red at once is the
point of D166 to D168 and is consistent with this entry: every byte that
moved after its receipts was a closing write, and a rendering that read
the slot went stale. This rule would not have caught that; the commit that
repaired the rendering on top of that head is one it does refuse as a
commit of the order (a test reads that commit where the clone holds it).

**Wiring.** `make evidence-atomicity-gate` reads HEAD for the open wave and
is an entry of `VERIFY` in `results/ci/closure_runbook.py`, before
`final-head-tests-gate`: `make closure-verify` no longer passes at a head
whose receipts name a commit off its history, carry another commit's hash,
or are followed by a commit that is not a closing write. It refuses a
working tree that differs from HEAD under `results/ci/`. It is not a step
of a tier and is not run by the hosted jobs; `make
evidence-atomicity-check` does not depend on the slot or on HEAD's wave.

**For the integration.** After a wave is archived, `make
evidence-atomicity-write` and commit `results/ci/evidence_atomicity/`
before the walk (it is under `results/ci/` and is not a closing write, so
a walk that rendered it after the receipts would fail its own gate).
Anything else under `results/ci/` that must change is committed before the
commit the receipts are run on. The wave-11 walk as it stands is
compatible: nothing is committed after the pushed-head entry commit yet,
and the next call writes a ledger row, which is a closing write.

**What was checked in the lane, and what was not.**
`tests/test_evidence_atomicity.py`, the whole file, and the tests of
`tests/test_closure_runbook.py`, `tests/test_slot_guard.py` and
`tests/test_final_head_tests.py` selected by name for the `VERIFY` list and
the gates; `scripts/slot_guard.py --check` and `scripts/skip_profile.py
--check` (the new test file names `results/ci/` and is in the D167 tier by
the static rule); `ruff` on the test file; `evidence_atomicity.py --check`.
Not run, by the rule of the worker phase: the whole suite, `make validate`,
any tier of `scripts/ci_validate.py`, `make writers-check`, the frozen,
provenance and privacy gates as make targets, `make slot-tier`, the D107
order. The gate has not been run on a real closed open-wave head, since
none exists: at this lane's HEAD it refuses, as every closing gate does.
Not done: the script is not registered with `make writers-check`; the
decision-range macro, the tag statement and the PDFs are not rebuilt (the
integration rebuilds what carries the number); `results/ci/README.md` does
not mention the new directory.

The number of this entry appears in `results/ci/evidence_atomicity.py`
(`DECISION`, the docstring), `results/ci/evidence_atomicity/` (generated),
`results/ci/closure_runbook.py`, the `Makefile`, `docs/CI-COVERAGE.md`,
`docs/RELEASE_ORDERING.md` and `tests/test_evidence_atomicity.py`; an
integration that renumbers it changes those and runs `make
evidence-atomicity-write`.

Reversal clause: to withdraw the gate, remove `["make",
"evidence-atomicity-gate"]` and its comment from `VERIFY` in
`results/ci/closure_runbook.py`; the gates are then those of D168. To
withdraw the whole, also remove `results/ci/evidence_atomicity.py`,
`results/ci/evidence_atomicity/`, the four `evidence-atomicity-*` targets
of the `Makefile` and `tests/test_evidence_atomicity.py`. The record is a
reading of git and is not evidence of any run; deleting it loses nothing
that git does not give again. A reversal outside `results/ci/` restarts
the D107 order.
||||||| bdb6ac6ef


## D179 (wave-12 lane `adversarial-w11-closure-release-audit`) — POST HOC: the pushed wave-11 head read against its verifier's report; the green run of the whole suite is a run of a commit that is not a closed head; neither store of a pushed head takes that run, so its receipts are stored beside the audit; the note of the closing call that was killed is kept as a byte copy; a decision file typed by a worker is read by the tools as the owner's, which is recorded; a final-head run made with an option variable of pytest set opens no gate; no closed head is claimed here (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no provider was called,
and no registered point, interval, decision or status changes. No receipt of
the slot, closing record, ledger, outcome or archive entry is written or
rewritten, no step of the closing order was run, and nothing was tagged,
uploaded or decided for the owner. Counts are not typed here: they are in
`results/audit/w11_adversarial/AUDIT.json`, rendered in `AUDIT.md` beside it,
both written by `scripts/w11_adversarial_audit.py`.

- **What was read.** `hillclimb/w11-integrated-malha` as origin holds it
  (the commit is `AUDITED_HEAD` in the script), the wave-11 verifier's
  report (verdict `needs-fix`, B1: the closing order stops at
  `local_receipt`), D166 to D176, and the tools those entries add. The
  verifier's figures that can be read from git (commits and merges since the
  wave-10 head, files added and changed, insertions and deletions in this
  log, the remote tags, the rows of the ledger) were read again and agree.
- **Finding 1: the green run is not a run of a closed head.** The hosted
  run of the pushed commit was read once through the API (`observe`) and is
  green in both tiers by the rules of D168. The commit it names holds no
  closing record and no outcome of wave 11, and its slot receipts are the
  wave before's, run on another commit and about other contents. The run
  says what the suite does at that commit. It is not evidence about any
  commit the closing order adds afterwards, which is the rule of D168; some
  tests assert more at a closed head than at an open one
  (`tests/test_release_ordering.py` branches on the verdict), so the equal
  number collected would not carry the result over either. Nothing in the
  tree said the contrary; the record now says it from the files.
- **Finding 2: the pushed head fits neither store.** D168 says a wave's
  pushed head is green or red in the files, never neither. With a pin of
  this commit held in memory only, `ci-final-head` (D145) refuses the run
  because the slot at the commit does not reconcile with it, and
  `final-head-tests` (D168) refuses it because it is green. An archive of
  wave 11 with this commit as its pushed head would therefore fail
  `make final-head-tests-check`, and a byte copy of its slot would be the
  receipts of wave 10. No third state is added here: the repair the
  verifier names (resume the walk to the fixed point) gives the wave a
  closed head, which the stores take. Until then the observation and both
  receipts are under `results/audit/w11_adversarial/head_run/`, byte for
  byte, checked against the digests the API gave and against the commit.
- **Finding 3: the kill of the closing call exists in one git directory.**
  D169 turns a killed call into a row written by the next call, from a note
  in the git directory, and states that a clone made after the kill never
  had it. That is the present case: the ledger at the pushed commit has no
  such row, and the note was in the git directory of the integration's
  clone only. `results/audit/w11_adversarial/killed_call_note.json` is a
  byte copy, read by this lane from that directory on the shared machine.
  No commit held it, so a reader of the tree cannot check its origin, and
  the record says so. Whoever resumes the walk in another clone copies it to
  `<git dir>/closure-fixedpoint.call.json` before the first writing call;
  the script of D169, unchanged, then writes the `interrupted` row. Resumed
  without it, the outcome of wave 11 would name no kill.
- **Finding 4: an owner's decision cannot be told from a typed file.** The
  template of the `prereg-v3` decision says a program cannot tell who wrote
  the file and that the commit which adds it is the owner's. In this
  history every commit, a worker's included, carries one author and
  committer name and none is signed, so the commit shows nothing either.
  The control runs the tool's own check: the template as printed is
  refused, and the same file with a name and a date typed by a worker is
  accepted. Tried on the tree and reverted, not committed: with such a
  file the certificate's row `owner_decision_to_push_on_file` holds and
  what remains before `push_permitted` are steps a program runs. The same
  kind of file is read by four more tools (the list is in the record); they
  were not exercised. What is added is narrow, and stated as narrow:
  `make w11-adversarial-audit-check` fails when one of the five files is in
  the working tree and in no commit, or was added by a merge commit or
  beside paths other than this log, and prints for a file on file that no
  program shows the owner wrote it. It does not and cannot show authorship.
  A decision on file is the owner's by the owner's word given outside the
  repository; a signed commit or tag would be evidence, and asking for one
  is the owner's choice, not made here.
- **Finding 5: a final-head run could be made with pytest's option
  variables set.** `final-head-tests-run` (D168) records a run as full when
  the command is the `test` step's. `PYTEST_ADDOPTS` or `PYTEST_PLUGINS` in
  the environment changes what that command does without changing it or the
  tree (a plugin from outside the tree can turn a failure into a pass and
  leave the number collected). `results/ci/final_head_tests.py` now records
  the names of those variables when set, never the values, marks the row as
  not full, and the gate does not read it. The gate also prints that a row
  is a file in the git directory taken as written: a row typed by hand
  passes, as before, and the run a later reader can check is the hosted
  one. No gate is relaxed; `tests/test_final_head_tests.py` passes
  unchanged.
- **What changes in D168, stated.** A local run with one of the two
  variables set was a full row and is not one now. Rows already written
  have no such field and are read as before.
- **Evidence, and its limit.** `tests/test_w11_adversarial_audit.py`: the
  record is rebuilt and compared, each finding is asserted from the record,
  the owner-file rule is run in scratch repositories both ways, and the run
  with a variable set is shown to open no gate while the same run without
  it does. Run in the lane: that file, `tests/test_final_head_tests.py`,
  and the static checks the entry's commit message lists. Not run, by the
  rule of the worker phase: the whole suite, `make validate`, any tier of
  `scripts/ci_validate.py`, `make writers-check`, any step of the closing
  order. The decision-range macro, the tag statement and the PDFs that
  carry it are not rebuilt in a lane; the integration rebuilds them, and
  `make provenance-gate` says so on this lane's head until then.
- **What stays open.** The wave-11 head is not closed and this lane does
  not close it. The `test` step of `scripts/ci_validate.py` reads the same
  two variables and is not changed (it is source outside this lane's
  reach of a small correction; hosted jobs set neither). The four other
  owner-decision tools have no control here. The record is about one
  commit: when the branch moves, it stays a statement about that commit.

- **Frozen-base record.** `make frozen-gate` on a commit after the pushed
  wave-11 head reads that head as an integrated head the record lacks. It
  was appended as pushed (`scripts/frozen_base.py advance`), as D175 did
  for wave 10; the frozen paths are identical between the two heads. The
  record names a pushed head, not a closed one: this head is not closed.

The number of this entry appears in `scripts/w11_adversarial_audit.py`
(`DECISION` and the docstring), `results/ci/final_head_tests.py` (comments),
the `Makefile`, `tests/test_w11_adversarial_audit.py` and the generated
record; an integration that renumbers it changes those and rebuilds the
record.

Reversal clause: revert this lane's commits. A final-head run with an
option variable set is then a full row again, the gate prints no sentence
about rows, and the two make targets, the script, its test and
`results/audit/w11_adversarial/` are gone; the stored observation, receipts
and note are observations and may be kept without the script. The reversal
touches `results/ci/`, `scripts/`, `tests/`, `docs/` and the `Makefile`;
the part outside `results/ci/` restarts the D107 order.
||||||| bdb6ac6ef


## D180 (wave-12 lane `prereg-v3-owner-execution-packet`) — POST HOC: the owner's package, the execution pack and the certificate of the unpushed `prereg-v3` tag are read together in one packet; the decision matrix is run in scratch copies and compared with a rule written beforehand; negative controls for a moved tag and for a record that no longer agrees are run and all stopped; a moved earlier registration tag passes the three records and is stopped by the packet only; the verdict in force is `no_push`; nothing is pushed and nothing is decided (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, in any repository or scratch directory; no history was
rewritten, no date was set by hand, no owner decision was written into the
tree.** Counts and hashes are in the generated files named below, not here.
The wave-11 verifier's blocking finding (B1, the unfinished closing order)
is not in this lane's reach and is not closed by it.

- **What D153 left.** Three records describe one object: the owner's
  package (D117), the execution pack (D139), the certificate (D153). Each
  has its own check. Nothing read the three together, nothing ran the
  combinations of decision, preflight and reading of the remote through all
  three, and the tests of the certificate set the pack's state by hand
  instead of rebuilding the pack.
- **The packet.** `scripts/prereg_v3_owner_packet.py` writes
  `results/provenance/prereg_v3_owner_execution_packet.json` and
  `docs/PREREG_V3_OWNER_EXECUTION_PACKET.md`. It runs the three checks,
  compares the tag object, the commit, the push verdict, the findings
  digest, the owner's command and the three states across the records,
  lists the pack's steps with the targets to run around each and when to
  stop, quotes the owner's commands from the pack and the certificate, and
  prints the decision templates with the name and the date empty.
- **The matrix.** Every combination of five owner decisions, three
  preflights and four readings of the remote is written into a scratch copy
  of the records, a plain directory with no git. The package, the pack and
  the certificate are rebuilt there by their own scripts, and the guard is
  called with the line a pre-push hook would be given. The result is
  compared with `expected`, a rule that reads no record. One combination
  permits a push: a completed decision to push, a go, no tag of the name in
  any reading.
- **The rule was corrected once.** As first written it expected exit 2 for
  a decision file that is not valid. The package's check fails on such a
  file, so the gate exits 1. The rule now says 1; the records were not
  changed to fit it.
- **Negative controls.** Each starts from the scratch copy in which a push
  is permitted and changes one thing: another identifier under the
  registered name in a reading, a lightweight tag of the recorded commit,
  the recorded object peeled to another commit, an earlier registration tag
  moved or gone, a record edited or left over from another state, a
  certificate edited to say push with its digest recomputed, a flipped bit
  of the tag object, a byte added to the registration text, a decision for
  other findings. A clone that holds a tag is played by a stand-in for
  git's answers. Every control is stopped; the packet's check fails if one
  is not.
- **Found.** A reading that lists `prereg-v1` or `prereg-v2` where the
  audit did not see it passes the package, the pack and the certificate,
  and the certificate says `push`. The postflight has a row for it and no
  record reads that row before a push. The packet's gate adds the condition
  and exits 1; the three scripts are not changed. The guard lets the
  owner's command through in combinations where the gate does not exit 0,
  because it reads the decision and the object and not the preflight; the
  packet lists those combinations.
- **The gate.** `make prereg-v3-packet-gate` exits 0 when a push by the
  owner is permitted by the records, 2 when it is not, 1 when a record is
  not valid or a registration tag moved. It exits 2 now, class
  `awaiting_owner_decision`. `make prereg-v3-packet-check` is run by
  `make provenance-gate`.
- **Limits.** Every decision, go and reading in the matrix and the controls
  is a fixture and says so. No scenario runs git against a repository that
  holds a tag. The remote was not read by this lane; the packet reads the
  committed observations. The packet imports the three scripts, so it is
  not an independent reading the way the certificate is.
- **For the integration.** The packet hashes the three records. When the
  pack or the certificate is rebuilt on the merged tree, run
  `make prereg-v3-packet` after them. The decision-range macro and the tag
  statement are left to the integrated head.
- **Reversal.** Delete the script, its two outputs, its test, the three
  targets and the line in `provenance-gate`. Nothing else reads them.
||||||| bdb6ac6ef


## D181 (wave-12 lane `fp-blind-adjudication-execution-rehearsal`) — POST HOC: the blind adjudication of the false-positive review is walked forward and taken back on placeholder codes with a copy after every step; an import can be taken back with a record, which voids the sheet; the key is read against the answers only after the seal; the sample's limits are read for shares that differ by stratum and for an interval that holds its level; still no human verdict (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no sealed result input and no earlier entry of this file. No
file of `fp_protocol.INSTRUMENT_FILES`, no issued file and no file of D163
or D172 is edited, so the D116 pin and protocol hash are the ones committed
and the records of D172 verify as they stand (a test asserts both). No
episode was run or rescored and no reported number changes. Numbers are not
repeated here; `results/v22/fp_audit/adjudication_rehearsal/` holds them.

- **What was open.** The wave-11 verifier's blocking finding is the closing
  order of the integrated head and is not this lane's. "No human FP verdict"
  stays open by design. D172 named what it left: one share in every stratum
  (a), an interval that covers less often than its level (c), a trail
  rewritten whole (g), and a single-rater reading written and not run (i).
  It had no way to take an import back and nothing that reads the key
  against the answers.
- **What is added.** `scripts/fp_adjudication_rehearsal.py`, which imports
  the functions of D116, D163 and D172 and edits none of them:
  `revert` takes the adjudicator's codes back out of the worksheet before
  the closure, for a reason from a closed list, with a record that holds no
  code and an entry `ADJ_REVERT` in the sheet's own trail. The adjudicator's
  file stays in place. The sheet is void afterwards: the import of D172
  refuses it a second time, and what is open goes to the two raters together
  as D116 has it. `verify` reads a trail with or without a reversal.
  `reveal` runs only on a closed, sealed and verifying review and prints
  counts: the adjudicator's code by position on the sheet and by rater, and
  two descriptive p values that gate nothing. `receipt` is one hash of the
  review's three directories. `next` is the reading of D172 with the case
  below. With `--root` the steps run on a scratch review outside the
  repository under `dryrun_` ids and the dry-run label; `fill` and `settle`,
  which stand in for people, exist only there.
- **What the rehearsal observed** (`REHEARSAL.md`; placeholder codes in a
  temporary directory, deleted). What each step adds and changes; that no
  step removes a file. Each step undone inside the closed review is seen by
  at least one committed check, and the page says by which. A review
  returned whole to an earlier state with the closure and anchors removed is
  that earlier state byte for byte: no check of the files can tell, and the
  page says so; a receipt or the commit of each step, kept outside the
  files, is what tells. The reversal leaves the worksheet as it was at
  issue. Reversals out of place are refused, each under a named check; a
  closed review with a reversal, altered four ways, is seen each time. The
  single-rater reading was run. The same walk is in `OWNER_REHEARSAL.sh` as
  commands, and each line was run through the script's entry point with its
  exit code recorded.
- **A finding about D172's reading.** When the adjudicator leaves an item
  open and the file is applied, `owner-next` of D172 stays at the stage that
  waits on the adjudicator and names the import, and that import is refused
  because a sheet is applied once. D172 is not edited. `next` here names the
  two raters and the worksheet instead. `adj-verify` of D172 does not pass a
  trail with a reversal; `verify` here is the one to run after one.
- **Limits read before any verdict** (`SEPARATION_LIMITS.md`). For each
  share of D172's grid, the same count placed where the estimate's exact
  variance is smallest and where it is largest; the coverage of D172's
  normal interval under each, which falls further below its level than
  under one share in every stratum; an interval from exact bounds per
  stratum whose coverage is at least the level on every scenario computed
  and which places fewer shares on either side of the one contrast the
  audit can move; and how many answered items the reveal needs before any
  outcome can differ from a coin, and before a given preference is found
  with the stated power. All enumerated, none simulated.
- **Limits of this entry.** Three placements per share were read, not every
  placement: the lowest coverage of the normal interval over all of them is
  not known. The exact-bounds interval is this entry's, post hoc, and is not
  the estimator of D064; which interval a share is quoted with is the
  owner's choice and is not made. The reversal is one kind: the whole sheet,
  before the closure. Nothing is taken back after the closure, and no single
  item is taken back. The reveal's counts on placeholders say that the
  arithmetic counts what was planted, nothing else. `OWNER_REHEARSAL.sh` was
  run under one shell on one machine. The placeholder raters disagree in a
  pattern a program chose; the number of items on a real sheet is unknown
  until two people have judged.
- **Left to the integration.** The number of this entry. `make validate`
  and the whole suite were not run in the lane. The new directory is in no
  release layer, writer listing or provenance listing, and
  `fp-adjudication-rehearsal-check` is wired into no gate.

Reversal clause: delete `scripts/fp_adjudication_rehearsal.py`,
`tests/test_v22_fp_adjudication_rehearsal.py`,
`results/v22/fp_audit/adjudication_rehearsal/`,
`docs/W12_FP_ADJUDICATION_REHEARSAL_REPORT.md` and the four Makefile targets
named `fp-adjudication-rehearsal*`. Nothing else reads them and every record
of D116, D163 and D172 stands as it was. If a real review was reverted with
this script before the withdrawal, its trail holds an `ADJ_REVERT` entry
that `adj-verify` of D172 refuses; that review is then verified with the
script at the commit that reverted it.
||||||| bdb6ac6ef


## D182 (wave-12 lane `seed521-rootcause-remediation-prototype`) — POST HOC: each cause of the seed-521 failure gets its own candidate correction, built in memory outside `src/` and measured for the worlds and committed rows it would move; no candidate is an honest retroactive fix; the negative result stands; nothing is adopted (2026-12-03)

Post-freeze entry, exploratory. No frozen file is edited: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. No gate file is rewritten, no episode was run or
rescored and no reported number changes. Every reading is a field of
`results/v3x_seed521/remediation/REPORT.json`, written by
`scripts/v3x_seed521_remediation.py build`; the rendering is
`docs/V3X_SEED521_REMEDIATION.md` (generated). The artifact is cited instead
of the value.

D084 to D174 composed and rehearsed one draft that changes both causes of
D069, the ledger and a J150 rule at once. This entry measures what none of
them did: each cause's correction alone.

- **The rule came first.** `results/v3x_seed521/remediation/PROTOCOL.json`
  names eight candidates, four pools, five retroactive conditions and four
  prospective ones, and was committed with the script before any pool was
  built (`build` refuses otherwise). It states what was known. H5 is a prior
  decision (D056, D110), not a measurement, and is false for every candidate
  but the frozen tree, so the retroactive verdict was foreseeable; the
  protocol says so. The readings that could have gone either way are H1 to H4
  and P1 to P4.
- **The frozen tree reproduces the failure** (`overall`,
  `candidates.K0_frozen.seed_521`), and the frozen worlds of both registered
  designs, read by the frozen engine here, give the committed clean rows of
  the engine-reading arms
  (`anchor_frozen_worlds_reproduce_the_committed_clean_rows`).
- **No honest retroactive fix** (`overall.honest_retroactive_fixes`,
  `overall.negative_result_stands`). The failing rerun (D059), the diagnosis
  (D069) and the failing guard on 601-660 (D054) stay as committed.
- **The first cause's corrections move the seed, not the class.** Undoing the
  extra draw (C3) or replacing the shared stream (C4) recovers seed 521 and
  fails P2 or P4: the injector still reaches aggregate rows the frozen rule
  does not read (`exposure`, `every_row_broken_in_turn`,
  `candidates.*.pools.*.failing_seeds`).
- **The second cause can be corrected in three places, with different blast
  radii** (`candidates.*.committed_rows_whose_reading_would_move`,
  `.worlds_changed_in_the_registered_designs`,
  `.pools.*.clean_arm_readings_that_move`): at the gate only (C1a), in the
  engine (C1b), at the injector (C2). The order by the rule is
  `overall.prospective_candidates_by_blast_radius`. C1a is the only candidate
  that passes the four measured retroactive conditions
  (`overall.candidates_that_pass_the_four_measured_retroactive_conditions`):
  no arm calls the oracle's `recompute`, so the rule at the gate moves no
  world and no row. It is still a gate amended after its failure was seen.
- **The world transform (C6)** recovers the registered gates and fails P4: it
  repairs worlds one by one and leaves the injector as it is.
- **Committed rows with a J100 break on an aggregate** are counted file by
  file (`committed_rows_census`), with the seeds, the families and whether an
  agent row cites the broken row itself. No committed episode was measured on
  the failing world of seed 521 (`committed_rows_census.rows_of_seed_521`).

Disclosed: after the build, the script's rendering call was changed to read
the report as written (key order); no measurement code changed. The report
lists the script under `protocol.hashed_files_changed_since_the_protocol`,
and `make seed521-remediation-build-check` was not rerun after that edit.

Not done, and not claimed:

- The fix. `src/` is as it was; nothing is adopted and no option of the
  owner's package (D162, D174) is chosen or added.
- `mild_scan`, `noisy_scan`, any agent, any loss profile but neutral. Counts
  of committed rows under the noisy regimes are read from the rows; the arms
  were not rerun there.
- The ledger change and the J150 rule of the composed draft, and the suite
  against any candidate applied under `src/`.
- Every range built here was already spent (D084, D110); the readings confer
  nothing on those pools.

Tests: `tests/test_v3x_seed521_remediation.py` (seconds).
`make seed521-remediation-check` is read-only; `make
seed521-remediation-build-check` rebuilds the pools and fails on drift
(minutes).

Reversal clause: if a rebuild drifts, or a candidate's swap is found to leave
a frozen module changed, the affected readings are withdrawn by a dated
entry. Removing the script, the test, the three Makefile targets, the note
and `results/v3x_seed521/remediation/` withdraws the lane; no other file
depends on them.
||||||| bdb6ac6ef


## D183 (wave-12 lane `h5-semantic-decomposition-deepening`) — POST HOC: the date repair of D150 is crossed with a semantic reference level; the two components add up with no interaction in any world; either repair alone leaves the registered margin unresolved, so "the margin rests on the parser alone" is not a sentence the fields give; the agent's lower semantic recall under the rewording is put against the classes that were not reworded; each sentence about H5 gets a computed status (2026-12-03)

Post-freeze entry, exploratory, continuing D058, D065, D126, D150 and D159. No frozen
file is edited: nothing under `src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`,
`AGENTS.md`, `taxonomy.json` and no sealed result input. The six inputs of D150 and
the D150 artifact are read and hashed, not written; `make h5-counterfactual-check`
was run on this tree and its outputs are byte for byte what they were. No episode
was run, rerun, dropped or rescored, no world was read, and no agent or API was
called. The registered H5 contrast, its interval, its Holm-adjusted p and its
reading are unchanged, and so is every number of D058, D065, D086, D126, D150 and
D159; none of their texts or scripts is edited. Every reading below is a field of
`results/v22_h5_interaction/h5_interaction.json` (written by
`scripts/posthoc_h5_interaction.py`); the artifact is cited instead of the value,
and this entry carries no result figure. If the integration renumbers this entry,
the lane name in the heading identifies it; the script and its artifact name the
lane and not the number.

- **Why.** The rewording changed two things for the frozen floor at once: the
  date stamp and the wording of the semantic classes. D150 repaired the first
  (the tolerant floor of D065) and left the second as it ran, so its account has
  a parser term and a residual, and its sentence "the registered margin is
  accounted for by one regular expression" was never put beside the other change.
  Nothing said whether the two add up or interact. D150's wording comparison of
  the agent's semantic recall is across two pools of different worlds and had no
  control for the pools. And the sentences a reader may write about H5 were
  guarded one at a time; no artifact listed them with a status.
- **The factorial** (`factorial`). Two repairs of the floor, crossed. The date
  level is measured: the D065 rows. The semantic level is not an arm: the floor
  is credited with each reworded semantic defect it missed, at the recall the
  frozen floor had on that class under the original wording in the companion
  cell, and no false positive is added. No rule repaired for the reworded
  semantics exists in the tree, and this entry does not write one; the level is
  a reference level under that assumption and every place that shows it says so.
  Per world and exactly (asserted in Decimal): registered margin = date-format
  component + semantic-lexicon component + interaction + remainder, where the
  date-format component is D150's parser term (required to be the committed
  field) and the remainder is the agent against a floor with both repairs.
- **The interaction is computed, and is zero.** `components.interaction_by_world`
  counts the worlds in which it is zero and `components.order_of_attribution`
  the worlds in which each component is the same taken first or second; the
  build stops unless that is every world (`no_interaction_in_any_world`). It is
  zero because the loss is a sum over defects and the two repairs touch
  different defects, which the control states as counts: the tolerant floor
  differs from the frozen floor on date defects only and has the same
  false-positive count in every world
  (`tolerant_floor_differs_on_date_defects_only`). That is a property of the
  scoring in this cell, not a finding about agents; what it buys is that a share
  of the margin does not depend on the order in which the repairs are taken.
- **What the cross shows.** The frozen floor finds every semantic defect of the
  companion cell and none of the reworded ones
  (`semantic_credit_is_the_whole_missed_exposure`), so the credit is the whole
  missed exposure. The semantic-lexicon component excludes zero
  (`semantic_lexicon_component_positive`). The margin is unresolved after either
  repair taken alone (`either_repair_alone_leaves_the_margin_unresolved`) and
  reads against the agent after both (`both_repairs_read_against_the_agent`).
  The date component's share of what the two repairs give back to the floor has
  one half inside its interval (`date_share_interval_includes_one_half`): neither
  component is resolved as the larger. D150's point stands (the parser term is
  larger than the margin); what does not follow from it is that the parser is
  the only thing the margin rests on. Under the reference level the semantic
  wording alone does the same to the reading. The components sum to more than
  the margin because the remainder is negative, so "share of the margin" has no
  single answer here, and the artifact gives the share of the floor's loss
  instead.
- **The sweep** (`semantic_repair_sweep`). The credited share is moved from
  nothing to all on a grid typed in the script; the reading of the margin, of
  the residual and of the semantic slice is taken at each step on the registered
  resampling stream, and the share at which each mean is zero is a ratio with an
  interval. The interval of the margin's break-even share has one inside it
  (`margin_break_even_interval_includes_one`); the upper end of the semantic
  slice's is below one half (`slice_break_even_upper_end_below_one_half`). So
  the semantic slice of D058 and D150 favours the agent against a rule that
  recovers nothing, and stops doing so against a rule that recovers a minority
  of the reworded semantic exposure without a false positive. Whether a real
  rule would is not measured.
- **Worlds with a date defect against worlds without**
  (`world_level_interaction`). Difference of means per term, the halves
  resampled independently, and a label permutation with a Holm adjustment over
  the comparisons that a date defect does not move by construction. Control:
  the parser term is zero in every world without a date defect
  (`parser_term_zero_without_date_defect`). The differences on the semantic
  slice, the semantic recall term, the agent's semantic recall and the residual
  are not resolved (`world_level_semantic_differences_unresolved`). The split is
  not randomised and each half is small: this is an absence of evidence at this
  size, not evidence of absence. The comparisons whose interval excludes zero
  are listed in `family` with the smallest adjusted p; they are fields, not
  findings, and no guard reads them.
- **Wording by kind** (`wording_by_kind`). The agent's recall under both
  wordings for the date class, the semantic classes and, as the negative
  control, the classes no rewording touched. The control's change is not
  resolved by count or by exposure (`control_classes_recall_unchanged`). The
  semantic change less the control's excludes zero by count
  (`semantic_drop_less_control_by_count_below_zero`) and is unresolved with a
  negative point by exposure
  (`semantic_drop_less_control_by_exposure_unresolved`). D150's sentence that
  the pooled change by exposure reads lower is unchanged as a field of D150;
  against the control it holds by count and not by exposure, and a reader who
  cites it should say which.
- **What a reader may write** (`framing`). Nine sentences, each with a status
  computed from named fields: `parser_term_is_the_whole_margin` is point only;
  `margin_rests_on_the_parser_alone` and
  `agent_beats_the_floor_with_both_repairs` are contradicted under the
  reference level, which is a bound and not a measurement;
  `agent_recovers_semantic_exposure_the_frozen_floor_does_not` and
  `components_add_up_without_interaction` are licensed;
  `agent_has_a_semantic_advantage_over_a_repaired_rule` is not measured;
  `date_defect_changes_what_the_agent_recovers_on_semantics` is not shown;
  `semantic_recall_drop_exceeds_the_pool_difference` depends on the weighting;
  `rewording_cost_the_floor_more_through_the_date_stamp` is point only. The
  build stops when a status differs from the one typed here
  (`framing_statuses_as_declared`). No sentence about a repaired rule or the
  assumed level can come out licensed for the agent from a field that is not
  there: an absent or malformed field gives no status.
- **Guards under mutation** (`guard_sensitivity`). The guards are a table with
  the kinds of D159. Every mutation edits a copy of the artifact in one place
  and records which guards stop and which sentences change status: one edit per
  clause that flips a reading, edits the entry does not speak about (sizes,
  one more world, unguarded fields, a limit), and absent or malformed fields. A
  mutation that stops a guard requires rewording: nothing is written until a
  new dated entry states the new reading. Every guard is stopped by a
  single-field mutation, no tolerated edit stops one, an empty slice does not
  let a count guard hold, and an unreadable field is a guard that does not hold
  and not a traceback. A guard that holds promotes nothing: the readings stay
  post hoc.
- **Declared after the fact.** The sentences, their statuses, the guards and
  the expected outcome of every mutation were typed after a first build was
  seen. They hold this entry to the build; they predict nothing. One rule was
  changed after that build: the status of the agent's recovery read the
  semantic-lexicon component, which is the floor's loss and not the agent's
  recovery, and now reads the slice at no credit.
- **Commands.** `make h5-interaction` writes the artifact and `SUMMARY.md`
  (under a minute, one core); `make h5-interaction-check` rebuilds both in
  memory and compares. `tests/test_posthoc_h5_interaction.py` reads the
  committed artifact, recomputes the framing, the guards and every mutation,
  and holds this entry.
- **Not done here.** The outputs are outside `results/v22/` and the script is
  not a step of `scripts/rebuild_v22.sh`, so the writers report and the D131
  chain are unchanged and neither target is in a CI tier; adding them is the
  integration's choice. The paper, the README and `docs/REPRODUCTION.md` are
  not edited: the README's sentence beside "the whole margin" (D164) and the
  paper's H5 paragraph say nothing this entry contradicts, and carrying the
  cross into either needs the PDF rebuilt. The generated files that name the
  last decision entry are left to the integration, as in earlier waves.
- **Limits.** Those of the artifact's `limits` field: post hoc; one cell, one
  agent arm, one episode per world; the semantic level and the sweep are
  arithmetic on the ledger with no false positive added, and a real rule would
  find some defects, miss others and raise false positives; the credit is what
  the floor did before the rewording, on other worlds; the zero interaction is
  a property of the scoring; the world-level split is not randomised; the
  control classes control for the pool only as far as their defects resemble
  the reworded ones; false positives were not audited by hand (D064, D116).

Reversal clause: delete `scripts/posthoc_h5_interaction.py`,
`results/v22_h5_interaction/`, `tests/test_posthoc_h5_interaction.py`, the two
Makefile targets and the pointer in `docs/HANDOFF.md`. Nothing registered and no
other artifact depends on any of it; D150 and D159 are as they were. If a floor
repaired for the reworded semantics is registered and run on a new slice, the
semantic level, the sweep and the two statuses that rest on them are replaced by
that measurement, not rebuilt.
||||||| bdb6ac6ef


## D184 (wave-12 lane `hf-package-publication-readiness`) — POST HOC: the two viewer configs of the Hugging Face card are loaded the way the card says, under several `datasets` versions, offline and without a token; the default config does not load under the older ones and the card does not say so; where it loads, a few values come back changed; the caveat is recorded and gated, the card and the files are not changed; nothing is uploaded (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. No token was read, created or asked for. The builder scripts, the
index under `release/hf-v2.2/`, the cross-gzip receipt, the offline proof and
every file under `results/ci/` are byte for byte what they were. Every
figure is in `results/release/hf_viewer_loadability.json` and its rendering
`docs/HF_VIEWER_LOADABILITY.md`; none is repeated here.

- **Why.** The wave-11 verifier's one blocking finding is the unfinished
  closing walk, which is the integration's and needs no source change; this
  lane does not touch it. Its subject is what a reader of the published
  folder would meet. Every record about the folder so far holds bytes: the
  index, the two builds, the independent audit, the cross-gzip receipt, the
  dry run. The card offers two JSONL files to `datasets.load_dataset` and to
  the dataset viewer and prints the line to do it. No script, test or note
  had read a row of either file with that library.
- **What was added.** `scripts/hf_viewer_loadability.py` with four commands.
  `static` parses every row with the standard library and counts the JSON
  type at each path; a path that is a string in some rows and an object in
  others is a conflict. `measure` builds, per requested `datasets` version,
  an isolated environment and loads each config from a scratch directory
  that holds the card's front matter and the two files under their
  repository paths, with the hub switched off and every hub variable of the
  caller's environment removed; it records whether the config loaded, what
  the library said if not, and each path at which a loaded row differs from
  the row of the file. `check` installs and contacts nothing: it makes the
  static reading again from the tree, derives the verdicts again from the
  recorded runs, renders the note again and compares the script's hash.
  `gate` exits 1 while a measured version cannot load a config and the card
  does not name the version it needs. Makefile: `hf-viewer-loadability`,
  `hf-viewer-loadability-check`, `hf-viewer-loadability-gate`. Tests:
  `tests/test_hf_viewer_loadability.py`, which installs nothing.
- **What it found.** In the default config one column is a string in the
  rows of some arms and an object in the rows of others. The older measured
  versions of the library stop on it; the newer ones load it by keeping the
  column as JSON. The boundary is between two adjacent releases, and the
  note names them. The second config loads under every measured version.
  The card prints the load line and does not say which version it needs.
  Where the default config loads, the row count is the file's, timestamp
  strings come back as datetimes, and one nested float comes back as a
  neighbouring float in some rows; the note lists the path, the rows and the
  size of the change. A reader that parses the file line by line gets the
  file. None of this is a property of a registered result: the files are
  the sealed ones, and what is described is one reader's handling of them.
- **What was not done, and why.** The card is written by
  `scripts/build_hf_artifacts.py`. One sentence there changes a builder
  script, and with it the index, the cross-gzip receipt and the offline
  proof, which are measured by commands this lane was told not to run (two
  folder builds per receipt) and which belong to the D107 order. The files
  themselves are sealed result inputs; making the column one type would be
  a change to them or a second, derived file in the folder, and either is
  the owner's choice. So the caveat is recorded as `open`, the gate says so
  with exit 1, and the gate is not part of `make validate`,
  `make hf-upload-gate` or the closing order: an incomplete card does not
  make an upload unsafe. `docs/HF_UPLOAD_RUNBOOK.md` gains a section that
  tells the person with the token to read the note before the last step.
- **What the receipt is tied to.** The sha256 of each config file, the
  card's front matter and the script. Not the index's source commit: the
  closing walk rewrites the commit on the card, and the two files and the
  front matter do not move with it, so the receipt is not a layer of the
  order and does not go stale at `make release-refresh`.
- **Rebuilt twice.** `measure` was run twice on this machine with the same
  version list; the two receipts differ in the script's hash only (the
  script was edited in between, without touching the probe's reading). The
  row number in the library's error differs from run to run and is written
  as a placeholder; nothing else moved.
- **Limits.** The dataset viewer was not observed: its library version is
  the hub's, it reads an uploaded copy, and nothing is uploaded. The loads
  read a local directory, not the repository by name and tag. One `pyarrow`
  and one python per `datasets` version, the ones the note names. Only the
  listed versions ran. `check` does not run a load again: a recorded run
  that was rewritten by hand, with the verdict derived from it, passes
  `check`, and a test states that. The list of releases between the two
  boundary versions is the public package index's answer at the time of
  the measurement. The wheels were downloaded from that index on first use;
  that is the only network the measurement used.
- **For the owner.** Three ways to close the caveat, none taken: (a) a
  sentence on the card naming the lowest version that loads, at the cost of
  a builder change and a walk of the order from step `index`; (b) a derived
  file in the folder in which the column has one type, beside the sealed
  one, which needs its own entry and a builder change; (c) publish with the
  card as it is and the note as the record. After any upload, the viewer of
  the default config is looked at by eye.

Reversal clause: delete `scripts/hf_viewer_loadability.py`,
`tests/test_hf_viewer_loadability.py`, the receipt, the note, the three
Makefile targets and the runbook section; no other file reads them, and
the builder, the index and the receipts are as they were. If the card
later states the version, `make hf-viewer-loadability-check` fails until
`make hf-viewer-loadability` is run again, and the caveat then reads
`stated_on_card`. Every reversal outside `results/ci/` restarts the D107
order.
||||||| bdb6ac6ef


## D185 (wave-12 lane `paper-claim-readability-audit`) — POST HOC: README, blog and paper source read for overclaim, status wording and provenance; where the legacy strong-floor means are quoted the passage now says which paired contrasts are resolved; the withdrawn pixel reading is qualified where the blog states it; result captions name their status; the November drafts carry a superseded notice; one script holds these to the committed files; no registered reading or number changes (2026-12-03)

Post hoc, and a reading of prose: no episode was run or rescored, no
artifact under `results/` other than the new record was written, and `src/`,
`taxonomy.json`, `CONTRACTS.md`, `AGENTS.md` and the registrations are
untouched. The wave-11 verifier's blocking finding (the unfinished closing
order) is not this lane's and is not addressed here.

- **What was found.**
  1. `README.md`, the first screen of `paper/blog.md`, the abstract, the
     second item of the introduction and the first paragraph of the
     conclusion quoted the three means of `ocr_rules_book4` beside the best
     pixel agent's, and said "reverses the reading", "remains ahead of every
     agent" and "priced lower than the best agent on every noise regime".
     The paired contrast in `results/v2/analysis.json` excludes zero on
     clean and mild scans and includes it on noisy scans. The body of the
     paper said so (the paragraph "The stronger deterministic floor changes
     the headline"); the five passages a reader meets first did not. This
     overstated the floor, not an agent.
  2. `paper/blog.md` was titled a "corrected v2.1 summary" while half of it
     is v2.2, and its headline paragraph said the pixel agent beats the naive
     `ocr_rules` floor decisively on noisy scans three paragraphs before
     saying that reading was withdrawn. Its BRL amounts were read by no test
     (D149 reads the README block and the abstract).
  3. Fifteen floats of the paper that print a reading had a caption with no
     word about its status: the v1 tables and figures (leak-exposed, D042),
     three legacy v2.1 tables, one of whose captions states the pixel effect
     that did not replicate, five v2.2 tables, and the two 8B floats. The
     caption of the regime table said "decisively" with no interval.
  4. `docs/ARTICLE.md`, `docs/article/malha-paper.md` and
     `docs/article/malha.tex` are a November draft of the first study. They
     say every claim is pre-registered and measured and link a public Hugging
     Face collection; the README said the stale duplicate under
     `docs/article/` "is removed", which was true of the PDF only. D164's
     audit note left a notice on them to the owner.
  5. Read and left: the v2.2 README section and the paper's v2.2 prose are
     generated or held by earlier gates; every use of "confirmatory" in
     README and blog is a denial or the registered name of a pool; the length
     of the abstract is already a note of the preflight (D085); the paper's
     figure 1 still draws the v1 surface, which its caption and
     `paper/V22_HOOKS.md` say.
- **What was changed.** One clause, derived by the script from the three
  `excludes_zero` flags, was added to each of the five passages of item 1,
  and the three intervals to README and blog. The blog's title, description
  and headline paragraph were reworded (item 2); its 8B section and the
  sentences other gates read are as they were. Fifteen captions gained a
  status sentence; "decisively" in the regime caption became "intervals
  excluding zero". The three drafts gained a notice above their unchanged
  text, and the README sentence now says the sources remain. No figure typed
  in the paper was changed and none was added to it.
- **The gate.** `scripts/claim_readability_audit.py` (`make
  claim-readability`, `make claim-readability-check`) writes
  `results/audit/claim_readability/claim_readability.json` and
  `docs/CLAIM_READABILITY_AUDIT.md` and fails on eight rules: the clause
  where the means are quoted; the blog's amounts against the analysis file,
  both directions; the withdrawn pixel reading qualified in its own
  paragraph; "decisive" tied to a contrast that excludes zero; a status word
  in every result caption, with the floats that carry no reading exempt by
  name; the notice on the drafts; every figure with a thousands separator
  typed in the v2.1 results section a rounded value of
  `results/v2/analysis.json` or `results/v2/citation_stuffing.json`; every
  figure file included or declared, the v1 copies byte copies of what the old
  generators wrote. `tests/test_claim_readability_audit.py` shows each rule
  failing on the edit it is there to catch.
- **What the gate does not show.** The typed-figure rule is membership in a
  set of rounded values: it catches a mistyped digit, not a figure attached
  to the wrong arm. In the paper source "decisive" may rest on an interval
  anywhere in its paragraph. The v1 sections' typed figures are read against
  no artifact. The status rule looks for a word, not for a true sentence. The
  rules were written after reading the prose they pass on.
- **Not done on this branch.** The paper source changed, so
  `paper/malha.pdf`, `paper/malha_v22_draft.pdf`, the arXiv manifest and the
  preflight are stale until the integration rebuilds them (one `pdflatex`
  draft pass of the edited source ended without error; no PDF was written).
  The target is in no aggregate gate (`validate`, `closure-verify`): adding
  it is the integration's choice. The full suite was not run.

Reversal clause: delete the script, its test, its two outputs and the two
Makefile targets to withdraw the gate; the prose edits stand without it. To
withdraw a prose edit, revert it in `README.md`, `paper/blog.md` or
`paper/malha.tex`; with the gate in place the matching rule then fails. To
withdraw the notices, delete the first lines of the three drafts and restore
the README sentence; the rest of each draft is byte for byte what it was.
Every reversal in `paper/` restarts the D107 order.

## D186 — wave-12 integration: nine lanes merged and one held back, entries renumbered, the closing order of wave 11 walked again on the merged tree and on the wave-12 branch, and the wave-11 verifier's blocking finding answered by that walk and not by this entry (2026-12-03)

Post-freeze entry. No frozen file is edited by the integration: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input (`make frozen-gate`, with the append-only gate of
D135 and the decision-metadata gate of D170). The integration ran no agent
episode and rescored none; no provider was called; no registered point,
interval, decision or status changes. Numbers are not repeated here. Nothing
was tagged, uploaded, deposited, submitted or opened as a pull request. What
was validated on the integrated tree, and what was not, is in
`docs/W12_INTEGRATION_REPORT.md` and in the files under `results/ci/`. This
entry does not say the head is closed: that is what
`make closure-fixedpoint-check CLOSURE_WAVE=w11` and
`make closure-verify CLOSURE_WAVE=w11` print at the head you read, and the
outcome of the closing run is in `results/ci/W11_CLOSING_OUTCOME.md` if that
file is about this head, and nowhere if it is not.

- **What was merged.** As merge commits on `hillclimb/w12-integrated-malha`,
  each from the pushed wave-11 head (`bdb6ac6ef`), in this order:
  `closure-resume-negative-controls`, `final-head-evidence-atomicity`,
  `adversarial-w11-closure-release-audit`,
  `prereg-v3-owner-execution-packet`,
  `fp-blind-adjudication-execution-rehearsal`,
  `seed521-rootcause-remediation-prototype`,
  `h5-semantic-decomposition-deepening`,
  `hf-package-publication-readiness`, `paper-claim-readability-audit`.
- **What was not merged.** `revenue-field-migration-decision-close` is held
  back whole. Its lane reports it as partial: a script whose build never ran
  to its end and a draft patch to `scripts/frozen_base.py`, with no report,
  no test, no target and no decision entry; the script names an entry that
  does not exist. A draft change to a gate with nothing run behind it is not
  taken. The branch stays on the remote as its lane left it. The
  decision-range macro and the tag statement were taken from no lane and are
  rebuilt once here.
- **Renumbering.** Every lane that wrote an entry numbered it D177. By the
  D067 rule they are numbered in merge order: D177
  (`closure-resume-negative-controls`, merged first and unchanged), D178
  (`final-head-evidence-atomicity`), D179
  (`adversarial-w11-closure-release-audit`), D180
  (`prereg-v3-owner-execution-packet`), D181
  (`fp-blind-adjudication-execution-rehearsal`), D182
  (`seed521-rootcause-remediation-prototype`), D183
  (`h5-semantic-decomposition-deepening`), D184
  (`hf-package-publication-readiness`), D185
  (`paper-claim-readability-audit`). Each of the eight was renumbered on a
  preparation commit before its merge, in the entry and in every file of the
  lane that states the number; generated files that state it were then
  checked against, or rebuilt by, the lane's own script on the merged tree
  (the report lists which). No entry merged before wave 12 was renumbered.
  All nine carry one date.
- **Wave-11 verifier report.** Verdict `needs-fix`, one blocking finding,
  B1: the pushed wave-11 head `bdb6ac6ef` is not closed; the D107 order
  stopped inside `local_receipt`. The verifier's remedy was to resume the
  walk with no source change. That is not what is done here, and the
  difference is stated: the wave-12 lanes are source, so merging them moved
  the contents the receipts are about and the first walk cannot be resumed
  over them. The order is walked again from its first step, as walk 2 of the
  same ledger (`results/ci/walks/w11.jsonl`), on the merged tree. Walk 1
  keeps its rows; the call that was killed inside `local_receipt` is entered
  as a carried row from the file the dead call left in the wave-11
  integrator's clone (`--found-journal`, D177), whose byte copy D179 tracks
  under `results/audit/w11_adversarial/`. The pushed wave-11 head itself is
  never closed: no receipt of the first walk exists, none is added
  afterwards, and its hosted run (green, stored by D179) is the run of an
  unclosed head. B1 is answered only if the checks named above pass at the
  head you read and the hosted run of that head is green; the report and the
  ledger say what happened, this entry does not.
- **One closing run, two branch names.** The slot of `results/ci/` still
  held wave 10's receipts and no wave-11 record existed, so wave 11 was
  never archived and stays the open wave. Its order is walked on
  `hillclimb/w12-integrated-malha`: `results/ci/closing_record.py` gains
  `CLOSING_BRANCH`, a table from an open wave to the branch its order is
  walked on, read by the runbook, the fixed-point wrapper and the atomicity
  gate of D178, and the closing record says in a sentence that the order was
  not finished on the wave-11 branch. `hillclimb/w11-integrated-malha` is not
  pushed to and stays at `bdb6ac6ef`. There is no wave-12 slot, ledger or
  record: when a later wave archives this slot it archives it as wave 11's,
  with the branch named here, and opens its own. One test that typed the
  branch name of the open wave reads it from the runbook
  (`tests/test_closure_runbook.py`); nothing it refuses changed.
- **Found by the integration in lane files, and what was done.** The
  notices D185 puts on three November drafts moved three files that the
  commits of the unpushed `prereg-v3` tag hold and that its closure resolved
  from this tree; read without git, the closure then left more files
  unresolved than it states (`tests/test_prereg_v3_closure.py`). The tag
  was reconstructed from the closure in a scratch repository and the
  closure exported again from it, which embeds the three earlier files
  under `results/provenance/prereg_v3_closure_blobs/`; the owner's package,
  the execution pack, the certificate and the packet were rebuilt after it,
  in that order. The tag object and every verdict are unchanged; no tag
  exists in the integration's clone outside that scratch directory. No
  gate, test or notice was edited for this. Section 4 of the report has
  the detail.
- **Frozen-base record.** Two lanes appended the pushed wave-11 head
  (`scripts/frozen_base.py advance`); the record holds it once, as pushed and
  not as closed, and the gate passes on the merged tree.
- **Rebuilt once here, taken from no lane.** Decision-range macro and tag
  statement, both PDFs (the paper source changed with D185 and the macro),
  the arXiv manifest, then in the D107
  order the release indexes, the paper preflight, the cross-gzip receipt and
  the offline proof.
- **The gates of D177, D178 and D179 are used on a real head for the first
  time.** Each was shown in scratch repositories only. If one of them
  refuses the real head, the head is reported as refused and the row stays;
  no check is edited to pass.
- **`prereg-v3` is not pushed.** `make prereg-v3-certificate-gate` and
  `make prereg-v3-packet-gate` are read at the merged tree; a verdict other
  than a permitted push means no tag is pushed. The integration writes no
  owner decision, makes no tag and moves none.
- **Open by the owner's choice, unchanged.** The card caveat of D184 (the
  default viewer config does not load under older `datasets` versions) is
  recorded as open and its gate stays outside `make validate`; the card is
  not edited. Seed 521 is not adopted and no correction of D182 is applied.
  The revenue-field choice is not made. No human false-positive verdict
  exists. Nothing is on Hugging Face; nothing was submitted to arXiv.

Reversal clause: revert the merge commit of a lane to withdraw it; the later
numbers are not reused. Withdrawing D178 takes `evidence-atomicity-gate` out
of `closure-verify`; withdrawing D185 restores the earlier wording and needs the PDFs and the arXiv manifest rebuilt. To walk
the order of wave 11 on its own branch again, delete the row of
`CLOSING_BRANCH`; the runbook then refuses this branch for that wave. Every
reversal outside `results/ci/` restarts the D107 order.

## D187 — wave-12 integration, found by the closing order: three tables of the paper allow a float page, because the paper preflight refused the log of the merged source; no word or number of the paper changes (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited and no registered
point, interval, decision or status changes. Numbers are not repeated here.

- **What failed.** Walk 2 of the closing order of wave 11 (D186) reached
  step `preflight` and `make paper-preflight` exited non-zero on one check:
  the log of the paper build holds a LaTeX warning. The warning is that a
  text page contains only floats. The captions D185 lengthened put three
  consecutive tables of the v2 results section (the primary grid, the
  paired contrasts and the H1 sensitivity grid) alone on a page. The lane
  did not build the paper, and the integration's rebuild of the PDFs before
  the walk did not read the log for warnings; `scripts/check_paper_layout.py`
  does not look for this one. The failed step is row 7 of
  `results/ci/walks/w11.jsonl` and stays.
- **What was changed.** In `paper/malha.tex` those three tables have the
  placement `[!htbp]` where they had `[!htb]`, which lets LaTeX set them
  as a float page. No sentence, caption, number, label or order changes.
  `paper/malha.pdf` and `paper/malha_v22_draft.pdf` were rebuilt and are
  the same number of pages as before; `paper/arxiv/MANIFEST.json` was
  rebuilt. The preflight script and its checks are unchanged.
- **What it costs.** `paper/malha.tex` is source: the walk that failed is
  over other contents, and the order is walked again from its first step
  as the next walk of the same ledger.
- **One earlier call of walk 2 was refused at `index`** (row 6): the
  upload plan names the source commit, which was not on the remote. The
  branch was pushed at that commit and the call repeated. That is the order
  working as written; it is noted because the row is in the ledger.

Reversal clause: restore `[!htb]` on the three tables; `make
paper-preflight-check` then fails on the warning. Any reversal restarts the
D107 order.

## D188 — wave-12 integration, found by walk 3 of the closing order: the hosted run of the pushed head is red on two tests, the local receipt call was stopped by the integrator before it reached the tests, and the two causes are repaired outside the gates; walk 3 closes nothing (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited and no registered
point, interval, decision or status changes. Numbers are not repeated here;
the counts of the red run are in its receipt on GitHub and in the ledger
where the order stores it.

- **What is red.** Walk 3 pushed its head (`f685f28c0`, the pushed-head
  entry of that walk) and entered `local_receipt`. The hosted workflow of
  that commit, run 47075855393, concluded `failure` in both jobs, on the
  test step, with two tests failing:
  `tests/test_closure_fixedpoint_resume.py::test_the_committed_ledgers_read_as_before_and_the_runbook_says_what_a_resumed_call_inherits`
  and
  `tests/test_posthoc_revenue_field.py::test_the_reader_list_is_the_tree_and_the_two_entry_points_are_on_opposite_sides`.
  Both fail the same way in the integration's clone at that commit. The
  head `f685f28c0` is a red head and is not closed. The hosted runs of the
  four commits pushed before it on this branch were cancelled by the
  workflow's own concurrency rule when the next push arrived; none of them
  is a verdict.
- **What exit status 143 of the local receipt is.** It is a signal sent by
  the integrator, not a time limit of the harness, not a resource kill and
  not a validation verdict. The fresh-clone run of `f685f28c0` had passed
  its steps up to and including `repro_v22` and was inside
  `repro_pool_sample`; it had not reached the tests. Once the hosted run of
  the same commit was red on tests that fail locally too, the receipt
  could not close the head, and the integrator ended the call (the wrapper
  and the fresh-clone run) rather than wait for it to fail. No receipt was
  installed under `results/ci/` (`fresh_clone_run` says so: not all steps
  passed, no tests read). The call is a `call_stopped` row of
  `results/ci/walks/w11.jsonl`, written by the next call from the file the
  dead call left. It is not counted as a pass or as a test failure
  anywhere.
- **Cause 1, a lane test whose premise the walk itself ended.** The test
  of D177 asserts that no row of the committed ledgers of waves 9, 10 and
  11 says `carried` or `left_in_slot`: true when the lane wrote it, since
  those are fields D177 introduces. The first real use of D177 is the row
  that carries the call killed in the wave-11 clone, in the wave-11 ledger.
  The test now holds the three rows wave 11 wrote before wave 12 to the
  old statement, as before, and holds every later row that says `carried`
  to being that one call: a stopped call of walk 1, carried, with nothing
  known of its slot, at most once. Waves 9 and 10 are held as before. No
  assertion on the tools was removed.
- **Cause 2, a record of D124 that lists who reads a revenue field.**
  `scripts/v3x_seed521_remediation.py` (D182) reads the `world.json` field,
  so the reader list of `results/v22_revenue_field/` lacked one row. The
  record was rebuilt (`make revenue-field`), and after it the three
  records that hash it or count from the tree: the owner's package of D136,
  the decision analysis and the lineage (their `build` targets). The
  differences are that one reader row, the count of readers in the owner's
  document, and the count of result files the lineage reads. No option is
  applied and nothing is decided. The test is unchanged.
- **Why neither was seen before the walk.** The integration ran the lanes'
  own test files and the closing tools' before the walk, and
  `tests/test_closure_fixedpoint_resume.py` passed then, because the row
  that fails it did not exist yet. `tests/test_posthoc_revenue_field.py`
  was not among the files run. The whole suite was left to step 4 of the
  order, which is where both were caught.
- **What it costs.** Both repairs are outside `results/ci/`: walk 3 is over
  other contents and the order is walked again from its first step.

Reversal clause: revert the commit of this entry; the two tests then fail
on any head whose wave-11 ledger holds the carried row and whose tree holds
the script of D182. Any reversal restarts the D107 order.

## D189 — wave-12 integration, found by walk 4 of the closing order: the pushed head is red on one test, locally and on the hosted workflow; the seed-521 lineage hashed the record D188 rebuilt and was not rebuilt after it; the lineage and the two records that hash it are rebuilt; walk 4 closes nothing (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited and no registered
point, interval, decision or status changes. Numbers are not repeated here;
the counts of the red runs are in the receipt copied under
`results/ci/walks/w11/walk-4/failed-local_receipt/` and in the receipts of
the hosted run on GitHub.

- **What is red.** Walk 4 pushed its head (`a2f4b6387`, the pushed-head
  entry of that walk) and ran `local_receipt` to its end. The fresh-clone
  run at the full tier failed on its test step with one test failing,
  `tests/test_v3x_adoption_lineage.py::test_read_only_check_passes`; every
  other step of the tier passed. The hosted workflow of the same commit,
  run 47091381012, concluded `failure` in both jobs on the same single
  test. The walk is a `step_failed` row of `results/ci/walks/w11.jsonl`,
  and the receipt and fresh-clone record the command left in the slot are
  committed as failed evidence, not as receipts; the slot was put back by
  hand as the runbook says (`git checkout`), and holds wave 10's receipts
  as before. `a2f4b6387` is a red head and is not closed. The hosted runs
  of the commits pushed between `f685f28c0` and it were cancelled by the
  workflow's concurrency rule; none is a verdict.
- **Cause.** `results/v3x_seed521/ADOPTION_LINEAGE.json` (D152) records
  the hash of `results/v22_revenue_field/revenue_field.json`. D188 rebuilt
  that record (one reader row added) and rebuilt the records it named
  after it; the seed-521 lineage was not among them, and its read-only
  check says a hashed file changed. D188's list was made from the
  revenue-field side and did not follow the hash into the seed-521
  records.
- **Repair, outside the gates and the tests.** The lineage was rebuilt by
  its target (`make seed521-lineage`); its one difference is that hash.
  Two records hash the lineage and were rebuilt after it, in order: the
  owner's package of D162 (`scripts/v3x_seed521_owner_package.py build`)
  and the owner's rehearsal of D174
  (`scripts/v3x_seed521_owner_rehearsal.py build`). Their differences are
  the hashes of the lineage and of the package, and the refusal messages
  of the rehearsal that quote the package hash and the hashes of the
  scratch owner files written from it; no step, outcome or count of
  either moves. As D165 and D176 state for the same two scripts, they
  were built in a clone of the integration head whose local branch
  carried another name for the length of the build; the scripts and the
  gate are unchanged, and the same limit holds (the steps say what holds
  in a clone that knows no integrated head beyond the record). The four
  read-only checks (`make seed521-lineage-check`, `seed521-owner-check`,
  `seed521-rehearsal-check`, `seed521-remediation-check`) pass on the
  integration tree after it. No file in the tree names the earlier hash
  of any of the four files that moved. No option is applied, nothing is
  adopted, and the owner's decision is still absent.
- **What it costs.** The repair is outside `results/ci/`: walk 4 is over
  other contents and the order is walked again from its first step, as
  walk 5. The decision-range macro, the tag statement, both PDFs, the
  arXiv manifest and the claim-readability record follow this entry.

Reversal clause: revert the commit of this entry and of the three
records; `tests/test_v3x_adoption_lineage.py` then fails on any head that
holds the reader list of D188. Any reversal restarts the D107 order.

## D190 (wave-13 lane `w12-closure-slot-archive-design`) — POST HOC: the slot of `results/ci/` changes hands under a rule a program holds; wave 11 is archived byte for byte from the objects of its slot commit before any record of a later wave exists; wave 12 has no slot, ledger or record of its own and that is recomputed; a receipt the archived wave left in the slot, or a stored receipt put back there, is refused as a receipt of the open wave; the open wave is wave 13 and its head is not closed here (2026-12-03)

Post-freeze entry, post hoc. No frozen file is edited: nothing under `src/`,
no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and
no sealed result input. No agent episode was run or rescored, no provider
was called, and no registered point, interval, decision or status changes.
Numbers are not repeated here; they are in the generated files named
below. Nothing was tagged, uploaded, submitted or opened as a pull request.
This entry answers the wave-12 verifier's non-blocking finding 3 (wave 12
has no closing record of its own; `results/ci/` wave 11 must be archived
first). It closes no head: the closing order of the wave-13 integrated
head is the integration's.

- **What was not held by any program.** Each integration archived the
  previous wave by hand (D154, D165, D176). `make ci-archive-check` compares
  the bytes of an archive with the blob of its slot commit. Nothing said
  when the archive was committed, so an archive reconstructed from history
  after the next record was written read the same as one made first. And a
  receipt is about the tracked tree without `results/ci/` (D080): the commit
  that archives a wave changes that directory only, so at that commit the
  receipts the archived wave left in the slot are green and about HEAD for
  `make ci-receipt-check-all`, and a closing record of the next wave
  rendered from them says yes. `tests/test_slot_transition.py` reproduces
  that on the tree's own wave-11 bytes: with the rule taken out, the record
  of wave 13 renders yes from the wave-11 receipts.
- **The archive.** `results/ci/slot_transition.py archive --wave w11` wrote
  `results/ci/w11/` from the objects of the slot commit (the head of
  `hillclimb/w12-integrated-malha`, where D186 ended the order), not from
  the working tree, with the stored run of that pushed head beside it. It
  refuses when a record of a later wave exists, when a destination holds
  other bytes, and when the slot commit does not hold the wave's record.
  The wave-11 record is pinned to the commit its receipts were run on and
  `closing_record.py --wave w11 --check` renders it byte for byte as before.
- **The proof of the order.** `results/ci/slot_transition/TRANSITION.json`
  (`make slot-transition-check`) gives, for every archived wave, the commit
  that added the archive, whether each file there is the blob of the slot
  commit, whether the slot still held those blobs in the parent of that
  commit, and which records of later waves that commit's tree held. Wave 11
  must hold all of it and does. Waves archived before this entry are
  recorded as they are and not required: the record shows that the wave-4
  archive was committed in a tree that already held the wave-5 record. That
  is history and is not repaired. The file names commits and does not
  depend on HEAD.
- **Moved contents.** `closing_record.moved_receipt_problems` asks two
  things of a receipt in the slot of the open wave, from the tree and git
  objects and no table: its bytes are not those of a file tracked under a
  directory of `results/ci/` (an archive, a stored run of a pushed head,
  evidence of a walk of an archived wave; a copy the open wave's own walk
  keeps of a receipt a killed call left is that wave's run and is not
  asked), and the commit it names holds the last
  archive directory file for file. A receipt that fails either is marked
  `MOVED` in the verdict block of the open wave's record and the verdict is
  no; the runbook's receipt steps do not hold on it, so the walk runs them
  again; `make slot-transition-gate` refuses the tree and is a gate of
  `make closure-verify`. An archived record is not asked: it is rendered
  from its own directory against its own commit. The atomicity gate of D178
  already refuses such a head at `closure-verify`, by the commits between;
  this rule refuses it earlier, where the record is written, and by bytes.
- **Wave 12.** D186 said a later wave archives the slot as wave 11's and
  opens its own. `closing_record.CLOSED_BY_EARLIER_ORDER` states that wave
  12 was closed by wave 11's order and `slot_transition.py` recomputes it:
  the order of wave 11 was ended on the wave-12 branch, and the head of
  that branch has the contents the wave-11 receipts are about. The record
  of that head is `results/ci/W11_CLOSING.md`. A `W12_CLOSING.md`, a
  `results/ci/w12/` or a wave-12 ledger fails the gate: it would be the
  wave-11 receipts under a second name. The header of a later record says
  this in a sentence and no longer lists wave 12 among the waves pushed
  without receipts. The open wave is wave 13.
- **The run of the pushed head.** `results/ci/final_head/w11/` stores the
  hosted run of the head of `hillclimb/w12-integrated-malha` and its two
  receipts, read once through the API (`make ci-final-head`); the rule of
  D157 asks for it before a wave is archived. The pin names the branch the
  commit was pushed to. `final_head_evidence.placement` compared a pin with
  the frozen-base entry numbered as the wave; for wave 11 that entry is the
  head pushed with the order unfinished, which D179 records as never
  closed, so the entry compared is now the one of the pin's branch. For
  waves 8 to 10 it is the same entry as before.
- **What this does not show.** Nothing here is a validation run. The slot
  still holds the wave-11 receipts, so `make slot-transition-gate` and
  `make ci-receipt-check-all` refuse this lane's head, by design, until the
  integration's closing run replaces them. The order proof reads the
  history of the clone it runs in; a history rewritten before the push
  would give another archive commit and a stale record. `PUSHED_HEAD` of
  wave 13 is empty until the integration enters it. Only the focused test
  files of this lane were run; the whole suite was not.

Reversal clause: revert the commits of this lane. Wave 11 is then the open
wave again, with its receipts in the slot, and `results/ci/final_head/w11/`
is gone; a later archive must be made before any record of a later wave.
To give wave 12 a slot of its own instead, delete its row of
`CLOSED_BY_EARLIER_ORDER` and add it to `WAVES`; the moved-receipt rule
then still refuses the wave-11 receipts as its evidence.

## D191 (wave-13 lane `final-head-flaky-zip-clock-fix`) — POST HOC: the test that was red once in the wave-12 closing run was red because its double of the hosted API wrote the same artifact twice with `writestr` under a member name, which stamps the wall clock at a two-second grain; the cause is reproduced with the clock as the only variable; the three doubles that zip a receipt now write through one helper that reads no clock, zone, platform or member order; the rule that refuses bytes that are not the digest is unchanged and is shown to refuse still (2026-12-03)

Post-freeze entry, post hoc engineering, tests only. No frozen file is
edited: nothing under `src/`, not `taxonomy.json`, `CONTRACTS.md`,
`AGENTS.md` or a `PRE-REGISTRATION` file, and no sealed result input.
Nothing under `results/` or `scripts/` is changed, so no gate, tier, receipt,
record, stored run or rule of `results/ci/final_head_evidence.py` moves. No
number in the paper or the README changes. This entry closes the wave-12
verifier's non-blocking finding 1 and nothing else of that report.

- **What was reported.**
  `tests/test_final_head_evidence.py::test_the_dry_run_applies_the_rules_of_fetch_and_writes_nothing`
  failed once for the wave-12 integrator, on the assertion that the third
  dry run of the test returns `OK`, and passed in every run of the verifier.
  The verifier's diagnosis was by reading and was not reproduced.
- **The cause, by reading.** The class `Hosted` of that file stands for the
  REST API. Its answer to the artifact listing states a digest per artifact,
  computed as the SHA-256 of `_zip(receipt)`; its `download` returns
  `_zip(receipt)` again, a second archive written later.
  `_zip` called `ZipFile.writestr` with a member *name*, and `zipfile` then
  stamps the member with `time.localtime(time.time())`, which the DOS field
  keeps at two seconds. `collect` in `results/ci/final_head_evidence.py`
  refuses an artifact whose bytes are not the digest the API gives. When a
  tick of the stamp fell between the listing and a download, the two
  archives differed in those bytes only, the download was refused and the
  dry run returned `REFUSED`. The production rule was right; the double
  broke the property of the API it stands for (one artifact, one digest).
- **The cause, reproduced.** `tests/test_fixed_zip.py` replaces `time.time`
  by a clock the test moves. With the helper as it was, kept in that file
  as a named wrong helper: two archives of the same bytes are equal inside
  one stamp and differ across the tick; the dry run of the committed
  evidence returns `OK` with the clock held still and `REFUSED`, with the
  message about the digest and nothing written, when the clock moves two
  seconds per reading. With the helper as committed now, the same dry run
  returns `OK` at every step tried and the clock is not read at all. What
  is reproduced is the mechanism and the outcome the red run reported; the
  instant of the integrator's run is in no file, so that run itself cannot
  be replayed, and this entry does not say it was. A side finding of the
  same test: before 1980 the old helper cannot write an archive at all.
- **The fix.** `tests/fixed_zip.py`, one function. Every member is written
  from a `ZipInfo` with the first DOS instant as its stamp, fixed
  permission bits, a fixed creator system and no compression, in name
  order. `tests/test_final_head_evidence.py`,
  `tests/test_final_head_tests.py` and `tests/test_ci_validate.py` build
  their artifacts with it; the last two never compared a digest and were
  not flaky, and are moved so that one way of writing a test zip is left.
  The member names and contents of each double are what they were.
- **What holds it.** In `tests/test_fixed_zip.py`: seeded random members,
  written twice in two orders at instants drawn on both sides of the
  second, minute, hour, day, year, leap-day, daylight-saving and
  first-and-last-DOS-date boundaries, under several time zones and with
  `SOURCE_DATE_EPOCH` set or not, give equal bytes, read back as the
  members, and one byte moved in a member gives another archive; the stamp
  is read from the bytes of the local header and the central directory;
  the property is run against helpers wrong in one way each (the clock as
  before, local time, UTC, the day only, the year only, the caller's
  order, other permission bits) and finds each; a scan of every tracked
  Python file fails, by file and line, on a `writestr`, a `ZipFile` opened
  for writing or a `make_archive` outside the helper and that test file,
  and the scan has its own controls; the hash of one known archive is
  pinned.
- **Evidence semantics.** Not weakened. The digest comparison is the code
  it was. `Hosted.break_digest` and a download with one byte moved are
  still refused, at a still clock and at a moving one, and the refusal
  cases of the test file are untouched. The double is closer to the API
  than before: a digest and a download of one artifact are the same bytes
  at any time.
- **Limits.** The pinned hash was the same under the two interpreters it
  was computed with on the lane's machine; an interpreter that writes
  another header for a stored member would fail that one test and no
  other, and the test says so. The scan reads Python sources by name: a
  zip written by a shell command or through an alias of `writestr` is not
  seen. A demonstration of the old helper under the real clock was run on
  the lane's machine and is not committed; it is not a result. The lane ran
  the four test files named here and no broader validation; the
  decision-range macro and the tag statement are not rebuilt here.

Reversal clause: revert the commit of the tests; the three files then write
their zips with `writestr` under a name as before and
`tests/test_final_head_evidence.py` can again fail when a two-second tick
falls between a listing and a download. Nothing outside `tests/` and this
entry was changed, so a reversal moves no record; it does change files
outside `results/ci/` and so restarts the D107 order.

## D192 (wave-13 lane `third-party-final-head-evidence`) — POST HOC: the local final-head rows get a way out of the git directory: an export a third party can read against the commit in any clone, and a tracked store that only a descendant commit may add to and no commit may edit; the two local runs of the wave-12 head are stored that way; the gate reads neither; a consistent bundle does not show that a run took place (2026-12-03)

Post hoc, tooling and evidence about a commit that is already closed. No
frozen file is edited, no episode is run or rescored, and no registered
point, interval, decision or status changes. Every path added is under
`results/ci/`, `tests/`, `docs/` or is the Makefile. Numbers are not
repeated here; they are in the stored bundles and in
`results/ci/final_head_local/REHEARSAL.json`.

- **What it answers.** The wave-12 verifier report, not blocking, 5: the
  rows `make final-head-tests-run` and `-observe` write (D168) are in the
  git directory of the clone that made them, no third party can read them,
  and a tracked copy of the run of `62cec51bc` can only come with a later
  commit. This is that later commit, and a rule for the next ones.
- **Export.** `results/ci/final_head_export.py export` writes one file
  outside the tree: the rows file of a commit byte for byte and, in place
  of the JUnit report, the id and outcome of every case, sorted. The report
  itself is not copied (it carries a host name and timings), and the text
  between the brackets of a parametrised id is replaced by a hash of it,
  because tests of the privacy and key gates are parametrised with strings
  those gates refuse; the first export without that mask was refused by
  both gates and was not committed. Rows cut short, or of another commit,
  are not exported.
- **Import.** `verify` runs in any clone that holds the commit and writes
  nothing. It recomputes: the rows are the bytes hashed; each row names
  the commit and the tree git gives for it; the contents hash; each
  verdict from the row's own fields; that a row called full has the
  command of the test tier and no pytest variable; that the case list has
  the counts and failing names of the row it belongs to; that every
  receipt in the clone's tree about the same contents collected the same
  number. Given the output of `pytest --collect-only` in a checkout of the
  commit, the case ids must be the ids collected.
- **What it does not show.** That the run took place. A local row is a
  statement by whoever ran the suite; a bundle that fits the commit can
  still have been typed. `verify` says so on every call, the bundle says
  so in its first field, and the `said_by` text is typed at export and
  checked by nothing. The run a reader can check without trusting anyone
  here is still the hosted one.
- **Tracked store, and the two rules kept.** `store` copies a consistent
  bundle to `results/ci/final_head_local/<commit>/<16 hex of the SHA-256
  of the file>.json`. No self-receipt: only rows of HEAD or of an ancestor
  are stored, and `check` fails a file whose adding commit is not a strict
  descendant of the commit the rows are about; the commit that carries a
  bundle is another head with rows of its own to earn. Append-only: a file
  is named by its bytes, is not replaced, and `check` fails when any
  commit in the history of the directory modified or removed one, also
  after the bytes were put back. The gate of D168 is unchanged and reads
  neither the store nor a bundle, and nothing here writes a row: an
  imported row opens no gate, which a test holds on the text of both
  scripts and in a scratch clone.
- **What is stored.** Two bundles of `62cec51bc`, the wave-12 head: the
  rows of the integrator's clone (a local run and the hosted observation)
  and the row of the verifier's clone (a local run). This lane copied both
  from the git directories of those clones on the shared machine, read
  only, and did not run the suite. Both verify as consistent and green,
  and their case lists are equal. The ids were collected once by this lane
  in a checkout of that commit and are the case ids of both; the record
  carries the hash of that list, and the list itself is not in the tree,
  so a reader who wants more than the hash collects again.
- **Rehearsal.** `rehearse` reads each stored bundle in a scratch clone at
  its commit (shared objects, only the store checked out), with one
  changed copy per rule of `verify`, then stores, commits and checks it
  there with one step per rule of the store. Every changed copy and every
  forbidden step was refused, and the scratch clone's gate stayed shut
  after the import. `rehearse --check` gives the committed record again.
  It did not at first: a `--check` run in a shell whose environment named
  a git author said the record was stale, because the scratch commits took
  that name and the record quotes one of their hashes. The script now sets
  the names in the environment of every scratch git call, a stale record
  prints its first differing line, and the record did not change.
- **Limits.** A shallow clone cannot read the whole history of the store
  and says so. The receipts of the hosted run a hosted row names are
  compared by hash with the receipts in the clone's tree and are not there
  for `62cec51bc` (the slot holds the run commit's); `verify` notes it.
  The failing names inside a red row are copied as written, so a red row
  with a parameter a gate refuses would be stopped by that gate at commit
  time, not by this script. The six Makefile targets are in no aggregate
  gate (`validate`, `closure-verify`, the hosted tiers): adding one is the
  integration's choice. The full suite was not run by this lane; the test
  file of this entry and the three gates of `make privacy-gate` were.

Reversal clause: delete `results/ci/final_head_export.py`, its test, the
six Makefile targets and the section of `docs/CI-COVERAGE.md` to withdraw
the tool. The stored bundles and the rehearsal record are then read by
nothing; removing them is a deletion under `results/ci/` that this entry's
own rule forbids while the tool exists, so withdraw the tool first. No
other gate reads any of these files. A change under `tests/`, `docs/` or
to the Makefile restarts the D107 order.

## D193 (wave-13 lane `repro-pool-tesseract5-harness`) — POST HOC: the Tesseract that `make repro-pool` depends on is probed and named before any world is written; a refused environment gets its own exit code and a receipt that cannot be read as a reproduction; receipts say hosted or local; a runbook and an unbuilt container file say how a machine is made able to run the check; the machine that wrote this did not run it (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No world of the pool was regenerated, no episode was
run or rescored, no provider was called, and no registered number, interval
or reading changes. No manifest under `results/v22/pool/`, no file under
`results/ci/` and no earlier record under `results/repro/` is changed.
Nothing was installed on the machine that wrote this entry, by the system's
package manager or in user space, and no container image was built. Nothing
was tagged, uploaded, deposited, submitted or opened as a pull request.

- **Why.** The wave-12 verifier's sixth non-blocking finding: `repro-pool`
  could not be checked on its VM, because the Tesseract on `PATH` there is
  the one Ubuntu 22.04 ships and the check stops on it. The stop was
  right. What it left to the reader was not: the exit code was the one a
  hash mismatch gives, the message did not say which binary was read or
  where it was found, a 5.x binary without `por` was not stopped and failed
  inside a world, and no record distinguished a machine that refused from a
  machine that reproduced, or a hosted run from a local one.
- **What was added.** `scripts/repro_pool_env.py`, five commands. `probe`
  resolves the binary as `src/malha/ocr/tesseract.py` does, reads its
  banner and its languages, reads the build the committed manifests name,
  and gives one of eight verdicts, five of them refusals (no binary; the
  variable set to something that is not a file; no version printed; a
  version outside 5.x; no `por`). `run` probes, calls
  `scripts/verify_pool_repro.py` only if the probe did not refuse, and
  writes a receipt whose outcome is a refusal, a sample reproduced, the
  whole reproduced, a mismatch, or an error, with the runner kind (the
  variables GitHub sets, or local). `check` reads a receipt and fails unless
  its outcome follows from what it recorded; the verdict is derived again
  from the recorded observation. `status` lists the tracked records that
  speak about the pool check, each labelled hosted or local, sample or
  full, with the commit it ran at. `controls` runs the offline negative
  controls. Makefile: `repro-pool-probe`, `repro-pool-receipt`,
  `repro-pool-env-check`, `repro-pool-controls`, `repro-pool-status`; none
  is added to `make validate`, to a tier of `scripts/ci_validate.py` or to
  the D107 order. `docs/REPRO_POOL_RUNBOOK.md` states the verdicts, the
  outcomes, the tracked records by kind, and three routes (the pinned
  user-space install that was already in the tree, a container, the hosted
  workflow). `tools/repro-pool.Dockerfile` is the container route; it was
  written and not built. Tests: `tests/test_repro_pool_env.py`, which needs
  no real Tesseract and no network.
- **What changed in an existing script.** `scripts/verify_pool_repro.py`
  asks the probe before it creates its scratch directory. A refusal now
  exits 3 (a mismatch stays 1, a match stays 0) and names the verdict, the
  binary, its source and the build the manifests name. A 5.x binary without
  `por` is now refused. A 5.x build other than the manifests' is compared,
  as before and as `docs/REPRODUCTION.md` says, and the report gains two
  fields (`tesseract_probe_verdict`, `tesseract_source`). On the build the
  manifests name, with `por`, no path through the script differs from
  before except those two fields: the same worlds are regenerated and the
  same hashes compared. `make repro-pool` is the same command.
  `tests/test_repro_tooling.py` is unchanged and passes.
- **What the machine that wrote this entry recorded.**
  `results/repro/pool_env/local_receipt.json`: a local receipt, verdict
  `not_5x`, outcome `refused_environment`, no world regenerated, no pool
  check called. It is the tracked evidence of a refusal and of nothing
  else. The pool check was not run there in the sample or in full, so the
  verifier's finding stays true of that VM; the hosted and local records
  that did run the sample, and the one that ran every world, are the ones
  already in the tree, at the commits they name.
- **Limits, stated.** The probe reads what a binary says about itself; a
  program that prints the manifests' version and lists `por` passes it. The
  hash comparison is what tests the bytes, and one test regenerates one
  noisy world through such a program and requires exit 1 and a mismatch.
  The runner kind is what the process was told by its environment; a hosted
  run is confirmed on GitHub. The hosted workflow is not changed and does
  not call `repro-pool-receipt`: hosted evidence of the pool sample remains
  the `repro_pool_sample` step of the `scripts/ci_validate.py` receipt. The
  container file names its base image by tag and installs uv by its
  installer; only Tesseract is pinned in it. `docs/REPRODUCTION.md` is not
  edited (it is a file of the release and Hugging Face indexes, which this
  lane was told not to rebuild); it still says the check "refuses a
  Tesseract that is not 5.x", which remains true and is now incomplete, and
  the runbook is where the rest is said.
- **What it costs.** A new decision heading: the decision-range macro and
  the records that follow it are the integration's to rebuild. A new test
  file enters the suite. A caller that treated every non-zero exit of
  `verify_pool_repro.py` as a failure sees no difference; a caller that
  tested for exit 1 on a refusal would. None in the tree does.

Reversal clause: revert the commits of this entry; `verify_pool_repro.py`
then refuses with exit 1 as before and the five targets, the runbook, the
container file, the receipt and the test file are gone. No registered
result, manifest or record of an earlier wave depends on any of them.

## D194 (wave-13 lane `hf-viewer-loadability-caveat-close`) — POST HOC: the open caveat of D184 is answered in the builder and held by versioned controls; the card names the lowest `datasets` version that loads, copied from the receipt; one of the four failing versions stops on differing keys and not on the mixed column; the committed index is not rebuilt here, and the gate says `INDEX PENDING` until it is; nothing is uploaded (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input; the two config files are byte for byte what they were.
No episode was run or rescored, no provider was called, and no registered
number, interval or reading changes. Nothing was tagged, uploaded, deposited
or opened as a pull request. No token was read, created or asked for, and no
hub was contacted. Every figure is in
`results/release/hf_viewer_loadability.json` and its rendering
`docs/HF_VIEWER_LOADABILITY.md`; none is repeated here.

- **Why.** The wave-12 verifier's non-blocking finding 2: the default config
  does not load under the older `datasets` versions, the card does not say
  so, and this must be closed before any upload. D184 measured it and left
  three ways to close it with the owner.
- **Reproduced.** `make hf-viewer-loadability` was run again with D184's
  version list. The loads of the files as published are, section for section,
  the ones D184 recorded (compared by script before this entry was written).
- **What D184's reading missed.** Each version now also loads three derived
  copies of the file it stops on: the mixed column written as JSON text,
  every row given every top-level key, and both. The copies are made in
  memory by `convert` of the script and are in no tree and no folder. They
  show that the failing versions do not all stop on the same thing: the
  oldest ones load once the column has one type, and the last failing one
  loads once every row has every key and does not load with the column
  change alone. So "a string in some rows and a struct in others" describes
  the file correctly and explains most of the failures, not all. The copy
  with both changes loads under every measured version. The note's table
  has each load.
- **Option (a) of D184, taken.** `scripts/build_hf_artifacts.py` reads the
  receipt from the commit it builds, copies its `card` section into
  `MANIFEST.json` as `viewer_loadability` with the receipt's sha256, and
  writes a block under the card's `load_dataset` line: the lowest version
  that loads, the versions that failed and loaded, the path with two types,
  the paths whose values come back changed, what was not observed, and a
  way to read the rows with any version. No version is typed in the builder
  (a test reads its source). It refuses a receipt that measured other config
  bytes than the ones it is building. A commit without the receipt, or with
  the older receipt, gets the card it got before, byte for byte: the
  committed manifest still renders to the committed card.
- **Option (b), as a checked plan and not as a file.** The derived copy
  with both changes is the conversion a second, loadable file would be. The
  receipt holds its digest, that it reads back as the rows of the file
  (for the added keys: after null-valued top-level keys are dropped on both
  sides, because a copy cannot tell a key a row lacked from a null it held),
  and that it loads under every measured version. Putting such a file in
  the folder is still the owner's decision and is not taken.
- **Versioned controls.** The receipt (schema /2) carries six rows, derived
  again by `check` from the recorded runs: a measured version below the
  stated minimum exists and each fails; the minimum and a later version were
  measured and load every config with the file's row count; the package
  index listed no release between the highest failure and the minimum; the
  config whose file has neither property loads everywhere; each copy reads
  back as the file; the copy with both changes loads everywhere. The gate
  refuses a statement whose controls do not hold. Each load now has its own
  cache directory per version, so a later version cannot read the Arrow
  file an earlier one wrote; D184's loads shared one, and the repeat with
  separate caches gave the same rows.
- **The gate, and what is still open.** The receipt no longer records
  whether the committed card states a version: the index is rebuilt after
  the receipt at every closing walk, and a receipt that held the answer
  went stale at that step (D184's reversal clause said so). `gate` reads the
  committed card live. It exits 0 only when the card holds the builder's
  block word for word and the index's manifest holds the entry it was
  rendered from. At this lane's head it exits 1 and prints `INDEX PENDING`:
  the committed index under `release/hf-v2.2/` was built before the block
  existed, and this lane was told not to run the folder builds. Step
  `index` of the D107 order (`make release-refresh`) writes the block; a
  test builds the card that step will write from the committed manifest and
  the committed receipt and shows the gate reads it as `stated_on_card`,
  and that it differs from the committed card by the block alone.
  `make hf-upload-gate` now starts with this gate, and so does
  `make hf-publish` unless it is a dry run. It stays out of `make validate`,
  where it would be red at every head between a source change and the next
  index.
- **Cost, stated.** The builder changed. The cross-gzip receipt and the
  offline proof name the builder they measured, so
  `make hf-cross-gzip-check`, `make hf-offline-proof-check` and
  `make hf-readiness` report them stale until steps 3 and 3b of the order
  are run again on the merged tree; `commit_invariant_sha256` moves with the
  new manifest entry at the next index. This lane ran none of those builds.
- **Limits.** Those of D184 stand: the dataset viewer was not observed; the
  loads read a local directory; one `pyarrow` and one python per version;
  only the listed versions ran, and a later release may behave otherwise
  (the card names a lowest version, not a highest). `check` does not run a
  load again. The `hf_hub_download` line of the block was not run; the card
  says so. The release list is the package index's answer at measurement.
- **Seen and not changed.** A line `||||||| bdb6ac6ef` (a merge marker)
  stands after the reversal clause of D184 in this file. The log is
  append-only; the line is left and named here.

Reversal clause: revert the commits of this entry. The builder then writes
the card without the block, the receipt and note are D184's, the gate is
D184's, and the two Makefile lines that put the gate before an upload are
gone; if an index was built in between, `make release-refresh` again. Every
reversal outside `results/ci/` restarts the D107 order.


## D195 (wave-13 lane `prereg-v3-owner-execution-completion`) — POST HOC: the certificate of the unpushed `prereg-v3` tag reads the earlier tags, the tag listings and the keys of the decision file itself; ten negative controls that the gate of D180 let through are stopped; the gate no longer takes the packet at its word and asks five things a record cannot hold; the matrix is also printed as an ordered table; an operator checklist is generated; the verdict in force is still `no_push`; nothing is pushed and nothing is decided (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json` or `AGENTS.md`, no
sealed result input and no earlier entry of this file. No episode was run or
rescored and no result number changes. **No tag was created, signed, moved,
deleted or pushed, in any repository or scratch directory; no history was
rewritten, no date was set by hand, no owner decision was written into the
tree, and the remote's tags were only read, by `git ls-remote`, when the
lane was set up and after its branch was pushed.** Counts and hashes are in the generated files named below, not here.
The wave-12 verifier's report has no blocking finding; its non-blocking
item 7 lists `prereg-v3` as not pushed by design, which this entry leaves
so. Its other numbered items are not in this lane's reach.

- **What D180 left.** The packet's gate added one condition to the three
  records, a moved earlier registration tag, and the certificate did not
  have it, so `make prereg-v3-certificate-gate` could exit 0 where
  `make prereg-v3-packet-gate` exited 1. The lane then wrote further
  controls against the scratch copy in which a push is permitted and ran
  them on the scripts as D180 left them. Ten came back with exit code 0.
  They are listed in the packet under
  `controls_the_certificate_let_through_before_d195`: `prereg-v2` deleted
  and made again as a tag object of the same commit; a `prereg-*` name the
  audit has no row for, and a near name of the registered tag; a preflight
  or a postflight with no list of tags; the postflight or the last
  observation removed; a decision file with `decision` twice (a JSON reader
  keeps the last and says nothing); a decision file with a key the template
  does not have; and a packet whose state says `push` with exit code 0 and
  the class `packet_not_valid`, digest recomputed, which the gate's own
  code exempted from the comparison with the records. The exit codes
  before the change were observed by the lane's probe and are not a
  committed artifact; the tests of the certificate assert that the
  unchanged fixture gives `push` and each changed one does not.
- **The certificate** (`scripts/prereg_v3_execution_certificate.py`, still
  importing none of the other scripts). `migration_state` gains two rows:
  every reading lists each tag the audit saw on the remote at the same
  identifier and as the same kind of ref (a lightweight tag has no peeled
  line), and no reading lists a `prereg-*` name without a row in the
  audit. A row that fails is `integrity_failed`. The authorisation gains
  one row: the preflight, the postflight and the last observation are each
  there and list the tags they read; without it the class is
  `awaiting_preflight`. The decision file is read with its pairs: a key
  that is there twice, or a set of keys that is not the template's, is a
  decision that is not valid. The certificate as committed has the same
  verdict and class as before.
- **The packet** (`scripts/prereg_v3_owner_packet.py`, schema `/2`). Its
  reading of the earlier tags is now the certificate's function, one
  implementation. The rule `expected` was changed for one value of one
  axis: with `earlier_tag_moved` it now expects the certificate class
  `integrity_failed`; before, it expected the class of the decision and
  the preflight, and exit code 1. No exit code of the matrix changes. The
  two findings of D180 about the certificate are kept with their counts,
  which are now zero. The controls are in four groups and all are stopped.
- **The gate.** `gate` compares the verdict, the class and the exit code
  of the packet with what the records give when it runs, for every class.
  When the records permit a push it asks what no record can hold: no
  reading dated after the clock, a go not older than 24 hours, an
  observation not older than the go, the commit the go was observed from
  an ancestor of the commit checked out, and no record of the packet
  changed and not committed. The 24 hours are a convention of the script,
  chosen by the lane, with no source. These conditions are run in the
  controls with a stand-in for the clock and for git's answers. They
  cannot change the exit code of the tree as committed, which is 2.
- **The ordered table and the checklist.** The matrix is also written as
  eleven rules in order, the first that fits decides; the build holds the
  table to every cell and requires every rule to be the first match of
  some cell. `docs/PREREG_V3_OPERATOR_CHECKLIST.md` is generated from the
  packet: what is never done, the list in six phases with what each
  command must give and what to do otherwise, the table, and every class
  the gate prints with its exit code. Steps B and D are the owner's. The
  commands are quoted from the pack and the certificate.
- **Tests.** `tests/test_prereg_v3_execution_certificate.py`: the fixture
  decision gains the two keys of the template it did not have, because a
  decision without them is no longer valid. Three assertions of
  `tests/test_prereg_v3_owner_packet.py` that stated the behaviour of D180
  (a moved tag stopped by the packet only, the certificate saying `push`
  beside it) state the new one. Tests are added for each new row, for the
  gate and for the checklist.
- **Limits.** Every decision, go and reading in the controls is a fixture.
  No control runs git against a repository that holds a tag. The control
  that edits the audit and the readings together is stopped because the
  tag statement is built from the audit; an edit that rebuilds the
  statement as well was not tried, and what would tell is
  `scripts/release_gate.py tags --check` in a clone that holds the tags,
  which the scratch copies cannot run. The guard is unchanged and still
  lets the owner's command through where the gate does not exit 0. The
  packet imports the three scripts.
- **For the integration.** This entry moves the last entry of the log: the
  decision-range macro, the tag statement and what follows them are left
  to the integrated head, as D180 left them. If the entry is renumbered,
  the string `D195` is in the two scripts, the two tests, the Makefile and
  the generated packet. After any rebuild of the pack or the certificate,
  run `make prereg-v3-certificate` and then `make prereg-v3-packet`.

Reversal clause: revert the commits of this entry. The certificate and the
packet are then those of D153 and D180, the checklist is gone, and the ten
controls named above exit 0 again.


## D196 (wave-13 lane `fp-blind-adjudication-owner-packet`) — POST HOC: the blind adjudication is rehearsed on placeholder codes for an adjudicator who does not return, returns late or leaves cells empty; an unreturned sheet can be withdrawn with a record; a ledger of receipts kept outside the review tells a review returned to an earlier state; what unresolved items leave open is computed from the committed sample; still no human verdict (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `taxonomy.json`, `AGENTS.md`, no
episode row, no sealed result input and no earlier entry of this file. No
file of `fp_protocol.INSTRUMENT_FILES`, no issued file and no file of D163,
D172 or D181 is edited (a test asserts it). No episode was run or rescored
and no reported number changes. Numbers are not repeated here;
`results/v22/fp_audit/adjudication_absence/` holds them. No person and no
model judged anything; every filled cell of the rehearsal is a labelled
placeholder in a temporary directory.

- **What was open.** D181 rehearsed an adjudicator who answers. It left
  the adjudicator who never returns unwalked, and named a receipt "kept
  outside the files" without saying how it is kept.
- **What is added.** `scripts/fp_adjudication_absence.py`, which imports
  the functions of D116, D163, D172 and D181 and edits none: `withdraw`
  (an issued, unreturned sheet is taken out before the closure, for a
  reason from a closed list, with a record that holds no code and an entry
  `ADJ_NO_RETURN` in the sheet's trail); `apply`, which refuses a file
  after a withdrawal; `verify` and `reveal`, which read a trail with or
  without one; `chain-add` and `chain-check`, a hash chain of the receipts
  of D181, one per step, in a file outside the review's three directories.
- **What the rehearsal observed** (`ABSENCE_REHEARSAL.md`). Rows headed
  FINDING are gaps of the existing tools that are recorded, not repaired
  there: a review closed over an unreturned sheet without a withdrawal has
  an adjudication trail no verification passes; `adj-apply` of D172 called
  directly applies a file after a withdrawal (the `verify` here then
  refuses the trail); the closure of D116 does not read the owner's policy
  and is written with items open under `adjudicate` (the count of D163 is
  what fails); a file with every cell empty is accepted and uses the sheet
  up. Rows headed NOT SEEN: a review and its ledger returned together to
  an earlier state verify, unless the ledger's head hash was written down
  somewhere else.
- **Consequences read before any verdict** (`ABSENCE_CONSEQUENCES.md`).
  Per cell, the share one unresolved item stands for; for the one contrast
  the audit can move, the placement of each scenario share of D172 with
  the unresolved items counted against the side being placed, by number of
  unresolved items; for the reveal, how many empty cells a sheet can carry.
  Enumerated, not simulated; with no unresolved item it is the reading of
  D181, which the offline check holds it to.
- **Limits of this entry.** Two placements of the unresolved items per
  count and one spread of the share, not all. The adverse reading is this
  entry's and is not an estimator of D064; it shifts the count a complete
  adjudication would give, which is a bound chosen for simplicity and not
  a model of who abstains. The withdrawal is before the closure only. The
  ledger proves nothing unless its head leaves the holder's hands. The
  placeholder sheet's size is the pattern's. `OWNER_ABSENCE.sh` was run
  under a shell once in the lane; the test runs its lines in process.
- **Left to the integration.** The number of this entry. `make validate`
  and the whole suite were not run in the lane. The new directory is in no
  release layer, writer listing or provenance listing, and
  `fp-adjudication-absence-check` is wired into no gate.

Reversal clause: delete `scripts/fp_adjudication_absence.py`,
`tests/test_v22_fp_adjudication_absence.py`,
`results/v22/fp_audit/adjudication_absence/`,
`docs/W13_FP_ADJUDICATION_ABSENCE_REPORT.md` and the four Makefile targets
named `fp-adjudication-absence*`. Nothing else reads them. If a real sheet
was withdrawn with this script before the reversal, its trail holds an
`ADJ_NO_RETURN` entry that D172 and D181 refuse; that review is then
verified with the script at the commit that withdrew it.

## D197 (wave-13 lane `revenue-field-migration-decision-deepening`) — POST HOC: the revenue-field choice is followed into every tracked reader, line of prose and training program; each equivalence assumption of D124–D173 is run against worlds no registered design holds, and those that do not survive outside the registered designs are reported; each option is taken back byte for byte on a scratch copy; the decision in force, that nothing is adopted, is made executable; nothing is adopted (2026-12-03)

**Status.** Post hoc, exploratory, not registered. No registered number,
committed row, frozen file, sealed input or protocol-hashed file changes. No
patch is applied to the tree. No owner decision file is written. No provider
was called. Nothing was tagged, uploaded, deposited, submitted or opened as a
pull request. The number is the lane's; the integration may renumber it
(`DECISION` in `scripts/revenue_field_decision_deepening.py` is the one place
the generated files take it from). Figures are not repeated here; they are
in `docs/REVENUE_FIELD_DECISION_DEEPENING.md`, which the script writes.

**What was open.** D136 listed the readers of the two fields under `src/`
and `scripts/` only. D151 and D161 scored committed rows and did not ask
where prose prints an amount that the other field changes, nor what a
training program does with the revenue. D124, D136 and D151 each rest on
sentences of the form "the fields are equal unless" and "a loss moves only
through", checked on the registered and legacy worlds and nowhere else.
D161 reversed each option to a tree with the same file hashes; modes, stray
names and steps out of order were not compared. And "no adoption" was a
sentence in five entries, with no command that fails when it stops being
true.

**What was done.** `scripts/revenue_field_decision_deepening.py build`
writes `results/revenue_field_deepening/deepening.json`,
`migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json` and
`docs/REVENUE_FIELD_DECISION_DEEPENING.md`. It reads every tracked Python
file with the two expressions of D124, every tracked prose file for lines
that name the revenue, and the prose outside the revenue-field documents for
renderings of the committed amounts that move. It builds, in memory and with
the frozen generator, worlds from seeds that are in no registered design,
legacy pool or training pool, and prices every injected defect on each field
with the frozen loss. It scores every committed row of the two registered
designs on each field and on two revenues no world has. It applies and takes
back each option on scratch copies under `results/generated/`, which are
deleted. `execute` holds the tree to the bytes of the three files an option
edits, the absence of the two files an adoption creates, the bytes of the
draft and the absence or validity of an owner decision file; it reads only.
The same function is run in scratch states against a table of outcomes that
is written in the script.

**What it found.** In the generated document, by section:

- Section 2.1: programs outside `src/` and `scripts/` read a field, two of
  them under `training/`; the draft routes none of them.
- Section 2.3: prose prints amounts that would read differently on the
  other field: legacy contrasts in the README, the paper source and
  elsewhere, and losses of the one registered world D124 found moving in
  three generated documents. No option reprices a committed row, so no
  option changes them.
- Section 2.4: the trace admission rule reads only a count of the match and
  does not depend on the field. `training/mlx_grpo.py` divides the loss by
  the revenue it reads, so its reward differs between the fields on a world
  where no miss price differs.
- Section 3: the assumptions about the mechanism survive (equal fields
  before injection, the cap, the profiles, the match, the order of arms).
  Four do not survive outside the registered designs: a class the
  registered worlds never showed moving the company.json field moves it
  when injected alone; under the generator's own draw a world with a
  differing miss price is more common than in the registered designs; in
  most registered worlds where the fields differ, one missed
  presentation-priced defect would have moved more than any committed row
  moves; and the loss over revenue differs where the loss does not. These
  are negative results for the wording of the earlier entries and they move
  no registered number.
- Section 4: every option is taken back to the same names, bytes and modes;
  every step out of order is refused and leaves every byte; every planted
  change is seen.
- Section 1: on this tree the outcome is no adoption, awaiting the owner's
  decision. Every scratch state gave the outcome written beforehand.

**The resolution.**

1. Nothing is adopted and nothing is decided. The owner decides (D136).
   The reading of D136 is unchanged: K now. Nothing here chooses between W
   and C.
2. The smallness of the committed effect is a property of the registered
   class mix, not of the two fields. An entry that cites it says so.
3. A training run that uses the reward of `training/mlx_grpo.py` names the
   field it read. The draft does not route that program.
4. `make revenue-field-no-adoption` is the statement that nothing is
   adopted. It is not in `validate`; the focused test runs the same
   function. `make revenue-field-adoption-gate` exits 2 by design.
5. `execute` cannot adopt. A decision file that names B, W or C stops it;
   the adoption is a new dated entry and a new package. No tool reads who
   wrote a decision file (D179), and this lane wrote none.

**What it does not show.** Which field the statute means. Anything about the
worlds a model was trained on: the training pool is not in the tree, and the
pools reported are what the tree's generator builds now for the seeds the
programs name. The reward of any committed training iteration on the other
field. Whether a line of prose is wrong under an option. Scan noise or any
arm on the fresh worlds: their moves are for every defect missed. The
rollback of commits, of the frozen gate's record or of rebuilt artifacts
(D173). The full suite and `make validate` were not run in the lane.

**What is added.** `scripts/revenue_field_decision_deepening.py`,
`results/revenue_field_deepening/deepening.json`,
`migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json`,
`docs/REVENUE_FIELD_DECISION_DEEPENING.md`,
`tests/test_revenue_field_decision_deepening.py`, four Makefile targets, one
paragraph in `docs/COVERAGE.md` and one in `docs/REPRODUCTION.md`.

Reversal clause: revert the commit of this entry and delete the files
listed under "What is added". No other file depends on them. An owner
decision supersedes the package: `revenue-field-deepening-check` fails once
`migration/revenue_field_draft/OWNER_DECISION.json` exists, and the entry
that records the decision removes or replaces the package.

## D198 (wave-13 lane `seed521-remediation-negative-result-deepening`) — POST HOC: the engine-level correction of D182 is priced on every committed row it would move and read through the registered analysis on scratch copies; the row transform is exact for scripted rows and cannot give an agent row, whose instruction changes; no honest retroactive fix; the negative result stands; nothing is adopted (2026-12-03)

Post-freeze entry, exploratory. No frozen file is edited: nothing under
`src/`, no `PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json`
and no sealed result input. No committed row is rewritten or rescored in
place, no agent was run, and the committed registered record
(`results/v22/registered_analysis.json`) is not rebuilt. Every reading is a
field of `results/v3x_seed521/blast_radius/REPORT.json`, written by
`scripts/v3x_seed521_blast_radius.py build`; the rendering is
`docs/V3X_SEED521_BLAST_RADIUS.md` (generated). The artifact is cited instead
of the value.

D182 counted the committed rows that would move if the aggregate rule lived in
the engine (its candidate C1b) and left three things unmeasured: by how much,
under which loss profile and scan noise, and whether a registered reading
moves. This entry measures them.

- **The rule came first.** `results/v3x_seed521/blast_radius/PROTOCOL.json`
  names three scenarios, five conditions for a row transform and three
  readings of the registered analysis, and was committed with the script
  before the build (`build` refuses otherwise). It states what was known. T5
  is the prior decision of D056 and D110 and is false; T4 was expected to
  fail from reading `src/malha/env/env.py`; so the verdict on the transform
  was foreseeable and the protocol says so. What could have gone either way
  is T1 to T3, every price, and R1 to R3.
- **The transform.** On each world whose J100 break is on an aggregate row
  (`moved_worlds`), the amended engine adds one finding, the same for every
  in-world scripted arm (`payload`). A committed row of such a world gains
  it; nothing else in the row changes. On the committed clean rows of the
  four in-world scripted arms the transform gives the rerun under the amended
  engine, finding for finding (`clean_validation`, T1). Every row it touches,
  in every file and under every scan noise, already holds the frozen engine's
  findings and the built world's defect list (`committed_rows`, T2). The
  count of rows agrees with D182's census
  (`agrees_with_the_census_of_d182`).
- **It cannot give an agent row.** The locked pre-pass of the agent
  environment gains the finding and nothing else (T3), and the instruction
  the agent reads lists the pre-pass, so it is another text
  (`moved_worlds.*.envs`, T4 fails for every rule set and world measured).
  The agent rows are bracketed: `S1_scripted_rows_only` leaves them as
  committed, `S2_first_order` adds the locked finding and holds the agent's
  own findings fixed, which no run has shown.
- **No honest retroactive fix** (`verdict.row_transform`,
  `verdict.negative_result_stands`). The failing rerun (D059), the diagnosis
  (D069), the failing guard on 601-660 (D054) and D182 stay as committed.
- **Prices.** Every touched row is priced under the profiles and rework
  costs of the registered grid (`committed_rows.rows`,
  `.total_by_family`, `.merged_file_cells`, `.by_file_family_noise`). Each
  touched row recovers one defect and adds no accusation; the delta of a row
  does not depend on the profile or the rework cost, which the report shows
  rather than assumes.
- **The registered analysis on scratch copies**
  (`registered_analysis`). `S0_committed` gives the hypotheses and guards of
  the committed record; the build refuses to write otherwise. Under
  `S2_first_order` no verdict, decision or number of H1 to H5 moves
  (`verdict.registered_readings`): both arms of every affected contrast gain
  the same amount on the same worlds. Under `S1_scripted_rows_only`, which
  no engine produces, the verdicts hold, the numbers of the contrasts that
  pair a scripted arm with an agent move
  (`registered_analysis.S1_scripted_rows_only.hypotheses_whose_numbers_move`)
  and one secondary decision moves
  (`.hypotheses_whose_decisions_move`; the note lists which). So the
  registered contrasts are insensitive to the correction only if the agent's
  own findings would not change under the other instruction, and that is
  the part nobody measured. Whatever a scenario reads, guard 6.1 failed on
  the confirmatory pool and no scenario passes it.
- **The candidates that change worlds** (C2 to C6 of D182) put committed
  agent episodes on changed worlds of the registered designs
  (`world_changing_candidates`). A scripted row there can be rebuilt by a
  program; an agent row would be a new provider run on a spent seed, in the
  cells of the hypotheses listed. That is a second reason, measured here,
  why none of them is retroactive.

Disclosed: the script was edited twice after the protocol was committed, and
the report's field `protocol.hashed_files_changed_since_the_protocol` lists
it. First, after the first build, the rendering gained the list of decisions
that differ from `S0_committed`. Second, the script stopped reading the
revenue field of the built world's manifest: the first build read it only to
score the clean reruns of T1, which made the script a reader of the field
D124 lists and would have staled that record; it now scores them with the
revenue the committed row carries, and the report no longer stores the
manifest's value. The report was rebuilt after the second edit; apart from
that one dropped field per world it is byte-equal to the first build.
`scripts/v3x_seed521_blast_radius.py build --check` was run between the two
edits and reported no drift; it was not run again after the second, whose
rebuild is the comparison just stated. The worker's environment was a sibling lane's virtualenv
called directly, not `uv run`.

Not done, and not claimed:

- The fix. `src/` is as it was; nothing is adopted and no option of the
  owner's package (D162, D174) is chosen or added.
- An agent under the amended engine. S1 and S2 bracket the locked finding
  only; neither is a result.
- A rerun of the arms that read an external OCR cache, or of any arm under
  `mild_scan` or `noisy_scan`: those rows are transformed, on the ground that
  the engine reads books the scan noise does not reach
  (`tests/test_v3x_seed521_blast_radius.py` holds that to the source).
- `results/v22/analysis.json`, the tables, the paper: not rebuilt on a
  scenario. The legacy gen 2.0 world of seed 521, the ledger change and the
  J150 rule of the composed draft: as in D182.

Tests: `tests/test_v3x_seed521_blast_radius.py` (seconds). `make
seed521-blast-radius-check` is read-only; `make
seed521-blast-radius-build-check` rebuilds and fails on drift (minutes).

Reversal clause: if a rebuild drifts, or the transform is found to differ
from a rerun on a row it was not validated on, the affected readings are
withdrawn by a dated entry. Removing the script, the test, the three Makefile
targets, the note and `results/v3x_seed521/blast_radius/` withdraws the lane;
no other file depends on them.

## D199 (wave-13 lane `adversarial-w12-release-scientific-audit`) — POST HOC: the wave-12 integrated head read against its verifier's report; the decision log holds conflict marker lines from two integrations, which stay and are listed, and one more is refused; the first screen of the README said the agent is not cheaper on the semantic classes where the committed split reads them for the agent, and is corrected; the cross of D183 is carried into the README and `llms.txt` beside "not wording"; the semantic reference level of D183 is read again at the lower end of its counts and no status moves; no closed head is claimed here (2026-12-03)

Post-freeze entry. No frozen file is edited: nothing under `src/`, no
`PRE-REGISTRATION*.md`, `CONTRACTS.md`, `AGENTS.md`, `taxonomy.json` and no
sealed result input. No episode was run or rescored, no world was built, no
provider was called, and no registered number, interval or reading changes.
Nothing was tagged, uploaded, deposited, submitted or opened as a pull
request. No receipt, closing record, ledger row, archived file or step of
the D107 order is changed or run. No earlier entry of this log is edited.
Every count and reading is a field of
`results/audit/w12_adversarial/AUDIT.json` (written by
`scripts/w12_adversarial_audit.py`, rendered beside it as `AUDIT.md`); no
figure is repeated here. What was read, what was run and what was not is in
`docs/W12_ADVERSARIAL_AUDIT.md`.

- **Why.** The wave-12 verifier's verdict is ready, with no blocking
  finding. This lane read the head as an opponent would, for what that
  verdict does not rest on: the closing evidence, the framing of D177 to
  D189, the H5 cross of D183, the first-read prose, and the numbers typed
  into it.
- **Found: conflict marker lines in this log.** Each lane entry of wave 12
  but the last, and one entry of wave 11, is followed by a line that is the
  base marker of a merge conflict: seven bars and the commit the lanes
  forked from. The integrations resolved the conflicts and left that line
  (`conflict_markers.lines`, read from the blob of the audited head, with
  the entry each one closes). In every case only blank lines stand between
  the marker and the next heading, so no text of an entry is inside a
  conflict section and none was lost
  (`every_marker_is_followed_by_blank_lines_and_a_heading`). The lines
  stay: the log is append-only (D135), the wave-11 one is in a listed base,
  and the wave-12 head will be one. They are noise in a file that is read
  as the record, and no gate looked for them. `check` now refuses a marker
  line in the log that the audited head did not hold, a copy of a known one
  included, and any marker line in the README, `llms.txt`, the Makefile,
  the frozen prose, `docs/*.md`, the paper sources, and the programs under
  `scripts/`, `tests/` and `results/ci/`. An integration that resolves a
  conflict in the log deletes all three kinds of line; the merge style that
  writes the base section is the one that leaves this one behind.
- **Found: one sentence of the README's first screen was wrong against the
  committed split, to the agent's disadvantage.** It said that on the
  semantically reworded classes the agent finds a minority of the defects
  "and is not cheaper". `results/v22/h5_decomposition.json` reads the
  semantic classes alone for the agent (`contrasts.semantic_classes_only`),
  which the v2.2 section of the same README, its D150 paragraph and the
  paper's table all say. What is not for the agent is the slice without the
  date-format class (`contrasts.without_surface_form_class`), which is what
  the paper's abstract and the blog say in full. The sentence has stood
  without that condition since before wave 12, and the readability audit
  of D185 looked for overclaim, not for the opposite. It now carries
  the condition and the words "post hoc"; the count in it and both readings
  are held to the file. A project that keeps the unflattering number does
  not get to misstate the flattering one either.
- **Found: D183 was in no first-read file.** D183 computes that "the margin
  rests on the parser alone" is contradicted under its reference level, and
  left the README, `llms.txt`, the blog and the paper as they were, on the
  ground that they say nothing it contradicts. The README's v2.2 heading and
  `llms.txt` say the margin is a date format, "not wording"; `llms.txt`
  said it with no word that it is a reading of the mean. Read by class that is the split of
  the mean. Read as "the wording did nothing to the floor" it is the
  sentence D183 says the fields do not give: the rewording took the frozen
  floor's recall on the semantic classes from all to none. One paragraph is
  added to the README below the D150 paragraph, with no figure, each clause
  held to a named field of `results/v22_h5_interaction/h5_interaction.json`
  (`h5_cross_in_first_read_files.readme_clauses`), and one clause to
  `llms.txt`. The D150 paragraph is byte for byte what it was. The heading,
  the blog and the paper are left as written and the record says so: the
  paper needs the PDFs and the arXiv manifest rebuilt, which is the
  integration's; the blog's "It is not a result about wording" should take
  the same qualification when that is done.
- **Attacked and held: the reference level of D183 is a count on few
  defects.** The credit is the frozen floor's recall under the original
  wording, which is every defect found, on a number of defects per class
  that for one class is small (`reference_level_at_the_lower_ends.classes`).
  D183 uses the point. With each class at the lower end of an exact
  interval for its count the credited share falls well below the whole;
  the mean is linear in the credit, so the share is exact, and the two
  statuses that rest on the level are read on the sweep of D183 at the grid
  values on both sides of it. Neither moves (`statuses_that_move`). That is
  an approximation of the interval and is said to be one: the sweep's
  credit is uniform over the defects and nothing is resampled here. The
  distance between that share and the grid value at which the margin's
  reading changes is in the record and is not large; a reader who cites
  the status should cite the level with it. `check` fails if a status
  moves.
- **Attacked and held, with nothing written.** The atomicity gate of D178
  at the audited head: read rule by rule for a commit it would let through
  (a receipt of another line, a path changed and changed back, a mode
  change, a merge, a file under the failed-evidence prefix that a step
  reads); none found, and `evidence_atomicity.py gate` prints ok there.
  D177 to D189 and the wave-12 report were searched for typed result
  figures: none found; they name fields and commits. D186's wording that wave 11 is closed on
  the wave-12 branch: stated in the entry, the generated record and the
  verifier's report alike. The verifier's non-blocking findings are other
  lanes' and are not touched here.
- **Declared after the fact.** The sentences, the fields they are held to
  and the level of the exact interval were typed after the artifacts were
  read. They hold this entry to the files; they predict nothing.
- **Checked in the lane, and not.** `tests/test_w12_adversarial_audit.py`,
  `tests/test_w10_adversarial_audit.py`,
  `tests/test_h5_date_floor_disclosure.py` and
  `tests/test_claim_readability_audit.py`, each whole;
  `scripts/claim_readability_audit.py` rewrote its record, whose only
  change is the hashes of the two prose files; the append-only gate; `ruff`
  on the two new files. Not run, by the rule of the worker phase: the whole
  suite, `make validate`, any tier, the D107 order, the PDFs. The two
  targets are in no tier and not in `make validate`; adding them is the
  integration's choice. Generated files that name the last decision entry
  are left to the integration, as in earlier waves.

Reversal clause: to withdraw the gate, delete
`scripts/w12_adversarial_audit.py`, `results/audit/w12_adversarial/`,
`tests/test_w12_adversarial_audit.py` and the two `w12-adversarial-audit`
targets of the `Makefile`; nothing else reads them. To withdraw the prose,
restore the sentence of the first screen and remove the D183 paragraph of
`README.md` and the clause of `llms.txt`, then run
`make claim-readability`; the first restores a sentence the committed split
contradicts and needs an entry that says why. The marker lines are not
removed under any reversal. Every reversal outside `results/ci/` restarts
the D107 order.
