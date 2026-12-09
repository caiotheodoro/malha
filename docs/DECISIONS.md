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

## D053 — drop the 4.69 GB GRPO adapter blob from history so main can be pushed (2026-12-09)

GitHub blocks files over 100 MiB, and `training/mlx_adapter_grpo/adapters.safetensors`
(4,685,457,542 bytes, git blob `d2de8f3c`) sat in the 53 commits after `9a4f9f38`, so
local main could not be pushed. `git filter-repo --invert-paths` removed only that path.
Commits whose trees did not change kept their SHAs: `prereg-v1`, `prereg-v2`,
`v2.1-corrected-artifacts` and `9a4f9f38` are unchanged, and the push is a fast-forward.
The 61 rewritten commits are listed old → new in `docs/commit-map-d053.txt`;
the graded commit `67ca16e` is now `95a111b`, and the local tag `paper-v2.1` moved from
`23cb82c` to `12523db`. The weights' sha256 is recorded in `training/WEIGHTS.sha256`, and
the path is now gitignored. Reversal clause: if the full checkpoint is ever needed, it is
restored from the local backup and published to a model store with this sha256, never
re-added to git.
