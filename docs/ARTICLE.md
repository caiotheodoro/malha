> **SUPERSEDED DRAFT (notice added 2026-12-03, docs/DECISIONS.md D185; the text below is unchanged).** This is a November 2026 working draft of the first study (v1). It is kept as history and is not the paper: the current paper is `paper/malha.tex` / `paper/malha.pdf`. Since it was written, the v1 agent rows were found to be leak-exposed (the v1 filesystem showed defect-class metadata, D042) and are reported as exploratory; a stronger deterministic floor was measured; and two v2.1 scan readings did not replicate. Statements below that results are pre-registered and measured, and links to a public Hugging Face collection, describe the state when the draft was written, not what the repository holds now (`README.md`, `docs/PROVENANCE.md`).

# Article plan — "Priced, not passed: what accounting agents actually lose"

Working title. Venue shape: benchmark + measurement paper in the
OSWorld/τ-bench/Terminal-Bench lineage, but the score is statutory money.
Target: NeurIPS D&B or an eval workshop; the negative results are load-bearing,
not caveats.

## The three claims (each pre-registered, each measured)

1. **C1 (artifact)**: a SPED-native RLVR environment can be built such that the
   oracle verifies agent audits by recomputation — never reading the answer key —
   with 100% gate agreement across 15 defect classes. (Positive, measured.)
2. **C2 (capability)**: frontier agent loops, priced in statutory fines, beat
   trivial floors but do not beat the deterministic rules engine they were
   supposed to obsolete — and one arm is statistically decisively *worse*
   (+4.8k BRL, CI excludes zero). (Negative, measured, separated.)
3. **C3 (trainability)**: free-tier imitation + RLVR at 8B scale cannot climb
   this task: SFT produces format-competent degenerate loops; GRPO cannot
   start because outcome variance is exactly zero across inits, seeds and
   temperatures. (Negative, measured, mechanistically explained.)

## Section-by-section

### 1. Introduction
Hook: every agentic eval scores pass/fail or rubric points; the economy runs
on expected loss. An auditor who misses R$40k of unrecorded NF-e and one who
flags 53 phantom defects are both "wrong" in a binary eval — but they cost
wildly different money, and the *direction* of error matters (precision vs
recall priced asymmetrically by the fine table). malha prices agents in the
fines the law actually charges. Contributions: environment, taxonomy, two
n=30 capability tables, failure-mode taxonomy, measured training negative.

### 2. The environment (C1)
World generation (full fiscal year: NF-e XMLs → journal → balancetes → ECD →
EFD-C), 15-class frozen taxonomy with substantive classes invisible to the
deterministic engine by construction, oracle-by-recomputation gate, loss
model from Lei 8.218/1991 art. 12. Determinism: byte-identical regeneration.
This section is short — the artifact is the repo; the paper carries the
design decisions that transfer: post-injection re-derivation, oracle never
reads answer keys, priced-loss-as-reward.

### 3. Capability measurement (C2)
Protocol: 30 worlds × k=3 episodes, mixed draws, paired bootstrap over worlds
(the world is the unit of randomness — D012). Arms: file_as_is,
flag_everything, malha_rules, gemini-hydrogen, deepseek-v4-pro (+partial
flash/pro evidence). The comparator is owned upfront: malha_rules is blind
on judgment classes *by design choice, not law of nature* — every rule it
misses is codifiable in principle. The right question is therefore not
"agent vs engine" but "what is the engine's blindness worth", and that price
is a declared judgment parameter: P(autuação), the probability the Receita
audits. Results are reported as a **regime map** over that parameter
(D024): under conservative enforcement (p=0.05) both agents are decisively
worse (+5.1k/+5.4k, separated); under aggressive enforcement (p=0.40)
hydrogen flips ahead of the engine (−3.3k). The boolean verdict was never
the honest object; the map is.

### 4. The class-conditional slice (the paper's best numbers, D023)
On the substantive slice, hydrogen recall is 0.578 where the rules engine
is definitionally 0.0 — agents add real, measurable capability exactly where
rules are blind. Yet the engine wins on expected loss because agent misses
are **non-selective**: hydrogen loses more to uncaught engine-detectable
defects (7.1k BRL/episode) than to judgment defects (4.7k) — defects the
engine catches for free. The failure is not absence of judgment; it is
absence of the boring reliability the engine has for free. The obvious
implication — engine-as-tool inside the agent loop, which the environment
already offers as `run_check` — becomes the paper's forward pointer.
Precision decomposition: hydrogen fp cost exactly 0.00 across 90 episodes;
over-flagging is a model property (pro), not an agent property.

### 5. The failure-mode taxonomy
Four model families, four distinct failure geometries:
- flash: stochastic per-episode whiff-or-solve
- pro: precision collapse (over-flagging; the expensive direction of error)
- hydrogen: deterministic per-class blindness (same loss across all episodes —
  whole defect classes systematically invisible)
- deepseek: stochastic bimodal whiffs with intact precision when engaged
This taxonomy is invisible to binary evals: whiff rates, flag-spam, and
class-blindness all average into the same accuracy number. Only the priced,
per-episode, per-class view separates them.

### 6. Trainability (C3, the negative)
SFT pipeline proven end-to-end on $0 (Kaggle T4, 80 verified traces, loss
0.39). Then the measured collapse: probe shows perfect tool-call syntax with
59/60 identical modal actions; zero findings across all eval seeds. GRPO:
zero outcome variance across 4 seeds × k=4 × {base, SFT} init × temperatures
— episodes_trained = 0, there is nothing to reinforce. Iron law inversion:
here SFT *destroyed* variance rather than creating capability. Framing:
the failure is measured in the model class at this scale/budget, not in the
pipeline — a useful negative for anyone budgeting agentic RL.

### 7. Limitations (named plainly)
n=30 worlds; single task mode (auditoria); synthetic texture vs real filings;
k=3 episodes; loss model is one reading of the fine table; hydrogen/deepseek
are moving vendor targets; pro evidence partial (rate-limit-cursed).

### 8. Related work
OSWorld/WorkArena/τ-bench (binary), GDPval (rubrics), Terminal-Bench —
none price money. Accounting NLP literature — none agentic. RLVR negative
results — scarce in print, which is part of why C3 matters.

## Figures (academic-figure-skill standards: one message each, restrained
semantic color, 89/183mm print width, vector PDF)

- **Fig 1** (schematic-led, 183mm): the pipeline — world generation → defect
  injection → agent loop → oracle recomputation → priced loss. One horizontal
  flow, artifact thumbnails (ECD fragment, XML fragment), the fine table as a
  small inset. Message: the score is statutory money computed by programs.
- **Fig 2** (quantitative grid, 183mm, 2 panels): (a) the regime map — paired
  margin vs malha_rules as a function of P(autuação), one line per agent arm
  with CI ribbons, zero line marked; conservative and aggressive endpoints
  annotated. (b) class-conditional recall bars: substantive vs engine-
  detectable per arm, malha_rules included (0.0 vs ~1.0 by construction).
  Message: the verdict is a map, and the capability is real but non-selective.
- **Fig 3** (quantitative grid, 183mm, the signature figure): episode-loss
  heatmap, rows = 30 worlds, columns = k episodes, one panel per model
  family (hydrogen, deepseek + flash/pro insets). Hydrogen shows solid row
  bands (deterministic), deepseek shows scattered cells (stochastic),
  pro shows uniform mid-loss smear (over-flagging). Message: failure modes
  have geometry, and the geometry differs by model family.
- **Fig 4** (asymmetric mixed, 89mm): the 8B collapse — left: probe action
  sequence (60 identical list_records icons); right: GRPO reward_std = 0
  across seeds/inits bar strip. Message: imitation collapse is robust, and
  zero variance means RL cannot start.
- **Fig 5** (quantitative, 89mm, optional): defect class × detection matrix —
  which classes the engine sees, which agents find, priced exposure per class.

## Evidence discipline
Every number in every figure/trace comes from committed artifacts:
results/rollout_c2_*.json, qwen_eval rows, probe.json, DECISIONS entries.
HF collection hosts the data. No transcribed numbers, spread published with
every margin — repo rules apply to the paper.

## Open questions the paper poses (not answers)
- Does the hydrogen/deepseek gap close with agentic scaffolding (sub-agents,
  memory) rather than model class?
- Is the 8B collapse fundamental at scale or a data-composition artifact?
  (The traces + adapter are public precisely so others can test this.)
- Do priced-loss rewards change RL outcomes where binary rewards fail —
  at scales where RL can start at all?
