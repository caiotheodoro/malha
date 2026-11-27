# Methodology — the forge recipe, applied to SPED

Copied in spirit (not verbatim) from the sibling forge line
(`reconforge`/`suture`/`specula`/`plumb`/`habeas`). The recipe:

1. **Seeded generator** draws true facts — a company, its economy, its
   postings, its filings — and injects a *known* violation set from
   `taxonomy.json`.
2. **Deterministic oracle** recomputes violations from the rendered artifacts
   — never from the ground truth it generated. A self-check gate regenerates
   on disagreement, so oracle agreement is a property of the pipeline, not a
   measurement.
3. **Contamination control** — task signature = SHA-256 over sorted
   ground-truth fields; splits signature-disjoint; a MinHash leak probe must
   read ~1.0 on an intentional leak and ~0.0 on a clean split.
4. **Train** — verifier-filtered SFT traces → Tinker LoRA → RL against the
   oracle → ReST-EM-style curation. ≥3 seeds; claims at mean − 1 SD.
5. **Judges** only for residual prose, never for core verdicts.

## The domain bet

Same bet as every forge repo, stated once: **find a task where the ground
truth is a program, not an opinion.** Accounting is the strongest instance in
the portfolio: double-entry is a self-verifying formalism *inside the data
itself* — debits equal credits, balancetes equal ledgers, bloco-9 totals equal
the file. The domain carries three oracle layers for free (L1 spec, L2
invariants, L3 cross-filing rules) before the injection log is even needed.

And it carries something no sibling had: **a legal price list.** Sibling
severity weights are judgment calls recorded in CONTRACTS. malha's are
statutes — art. 12 of Lei 8.218/1991 prices presentation, omission and
incorrectness directly. Where judgment is unavoidable (the probability a
substantive defect becomes autuação), it is quarantined into a declared
parameter with three profiles.

## The four justification axes (every forge README states them)

| Axis | Here |
|---|---|
| Closed rule surface | The ECD + EFD-Contrib leiautes are published, versioned specs. The v1 subset is declared in `data/spec/`; the rest is named in `docs/COVERAGE.md`. Reforma Tributária (IBS/CBS) is *excluded* until its rules freeze — it is a scope threat, not an opportunity. |
| Public ground truth | Three layers: the leiaute spec itself, the arithmetic invariants, the injection log. Plus public calibration data (SICONFI MSC, CVM DFP, CGU NF-e). |
| Dollar-denominated pain | Statutory fine schedules + rework. The market proof exists: commercial tools (e.g., LTT NAXX) already sell pre-filing SPED review — but ship no open env, oracle or trained model. |
| No LLM-native adjudicator | Rule engines and SaaS checkers exist; an agentic env with verifiable reward and priced outcomes does not (`docs/SURVEY.md`). |

## What is deliberately different from the siblings

- **The verifier is also an arm.** `malha_rules` competes as a scripted agent.
  The experiment's standing question is whether a model adds anything on top
  of it — the assay lesson turned into design.
- **Severity is law**, not a table we invented. The residual judgment
  parameter (P_aut) is quarantined and triple-profiled.
- **Training is outsourced by design.** Tinker, not a local GPU — the 4 VMs
  orchestrate. This trades infra control for reproducibility notes: Tinker
  job IDs, sampling params and renderer configs are logged per run.
