# Hand audit of the agent arms' false positives — method

Status and numbers are generated: `results/v22/fp_audit/REPORT.md`
(from `results/v22/fp_audit/fp_audit.json`, by `scripts/build_v22_fp_audit.py`).
This file is the method and holds no result. Decision entry: D064.

## The question

The scorer counts a finding as a false positive when it matches no injected
defect in class and anchor, and prices it at the rework cost. D056, D057 and
D058 each leave open that some of these findings may be true statements about
the synthetic world that a competent reviewer would raise. Only a person
reading the world's artifacts can settle that. Until one does, the registered
numbers stand as they are and the paper says the audit was not done.

## What the script does without a person

```bash
uv run python scripts/build_v22_fp_audit.py           # write
uv run python scripts/build_v22_fp_audit.py --check   # fail if stale
```

It reads only committed files (the merged episode rows, the registered
analysis, the subtle texture inventory) and writes, under
`results/v22/fp_audit/`:

| File | Content |
|---|---|
| `fp_population.jsonl` | every false positive of every API-agent episode, with a stable `fp_id`, the claim, its citations and its mechanical category |
| `fp_audit.json` | counts per cell, category and claimed class; rate per world with a bootstrap interval; recurrence; the sampling design and strata; the post hoc bound; the state of the hand audit |
| `sheets/sheet_primary.csv` | the blind sheet: the sampled items in hashed order, without arm or category |
| `sheets/sheet_reliability.csv` | the subsample for a second rater, same columns |
| `sheets/key.csv` | arm, category, stratum and sampling weights per sampled item |
| `REPORT.md` | the same numbers as prose and tables |

and the two paper tables `v22_fp_audit_cells.tex` and `v22_fp_audit_bound.tex`.

**Mechanical category.** Assigned by program, the first that holds:
handed over unchanged by the arm's deterministic pre-pass; cites the anchor of
an injected defect of another class; cites a benign texture item (subtle slice,
definition of D058); the world holds an injected defect of the claimed class
that no citation reaches; none of these. A category describes where a finding
points. It is not a verdict on whether the finding is right.

**Sample.** Strata are cell × category. Small strata are taken whole, larger
ones at a fixed fraction with a floor; the constants are at the top of the
script and in `fp_audit.json`. Selection and sheet order are ranks of SHA-256
over a fixed seed string and the item id, so the draw does not depend on row
order and cannot be tuned after the fact without changing the seed string, which
D064 fixes.

**Bound.** Each registered contrast with an agent arm is recomputed with a share
q of the agent-originated false positives unpriced. The loss is exposure of
missed defects plus the rework price per false positive, so forgiving one lowers
its arm's loss by that price and recovers nothing else. q = 1 is the largest
shift an audit could produce in the agent's favour. It assumes every such finding
is upheld, which no one has shown. All rows are post hoc.

## Procedure for the auditor

1. Regenerate the worlds (`docs/V22_GENERATOR.md` s.6); they are deterministic
   and not committed. Use the world of the row's `pool` and `seed`, at the
   row's `noise` level for scans.
2. Work through `sheet_primary.csv` in `audit_order`. Do not open `key.csv`,
   `fp_population.jsonl` or the world's `truth/defects.json` first. For each row
   read the claim (`claimed_class`, `detail`) and open every cited record.
3. Enter one verdict code, what was opened in `evidence_checked`, your name and
   the date. Leave the verdict blank if the row was not judged.
4. Save as `results/v22/fp_audit/verdicts/<auditor>.csv` and rerun the script.
   A second rater does the same with `sheet_reliability.csv`.

| Code | Meaning | Counts as a false accusation |
|---|---|---|
| `false_claim` | the stated facts are not in the world's artifacts | yes |
| `true_fact_not_a_defect` | the facts are right; they are not a compliance problem | yes |
| `true_fact_defensible_flag` | the facts are right and a competent reviewer would raise them, though nothing was injected there | no |
| `real_defect_mislabelled` | describes a real irregularity under the wrong class or with citations that miss it | no |
| `undecidable` | cannot be settled from the world's artifacts | yes (conservative) |

## Evidence sheets, reviewer guide and sheet checker (D071)

Added after D064, with no verdict entered. `results/v22/fp_audit/evidence/`
holds one sheet per sampled item with the cited records, their context and the
records linked by document number, read from the regenerated world by
`scripts/build_v22_fp_evidence.py` (which never reads the key, the population
file or a world's truth files); counts are in `EVIDENCE_MANIFEST.json`. The
step-by-step guide for the person judging is `docs/FP_AUDIT_REVIEWER.md`.
`scripts/check_v22_fp_verdicts.py` validates returned sheets and their
attestations and lists warnings; it does not judge, and its string matches are
not an estimate of anything.

## Review instrument (D082)

Added after D071, with no verdict entered. `scripts/fp_review.py` checks that
the evidence of every sampled item is complete
(`results/v22/fp_audit/instrument/READINESS.md`), gives each item a checklist,
runs a rehearsal that asks for no verdict on practice items outside the sample
(`results/v22/fp_audit/rehearsal/`), takes a person through the sheet at a
terminal, and freezes two raters' independent sheets by hash before they
reconcile. Reconciliation never edits a sheet under `verdicts/`, so the kappa
and the estimate below stay on the independent verdicts.
`docs/FP_AUDIT_INSTRUMENT.md`.

## Live image record and blinding measurement (D092)

Added after D082, with no verdict entered.
`results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.md` records one complete
comparison of the scan images of a regenerated pool with the hashes in the
evidence. `scripts/fp_blinding_audit.py` measures how well the origin of a
sampled finding (pre-pass or model) and its arm can be guessed from the
columns of the blind sheet, and gives reviewers a way to record their own
guess after attesting; the report is
`results/v22/fp_audit/blinding/BLINDING_AUDIT.md`. Neither changes the
sample, the key or the estimate.

## Blind view of the claim text (D099)

Part of what D092 measured is not the claim. The pipeline writes a label in
front of a finding it hands over: a rule identifier, a rule-set name, or the
mark of a confirmed warning. `scripts/fp_blind_view.py` removes that label
for the reader, with one function applied to every row, and changes no issued
file: the sheets, the key, the evidence and the D092 report are as they were,
and a verdict is still filed on the issued row. The review tool, the practice
loop, the origin question and the blind reading packet show the view. The
sheets in the view and their manifest are under
`results/v22/fp_audit/blind_view/`.

`results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.md` repeats the D092 guess
on the view, beside the D092 numbers. Read it as a negative result about the
view: the label is gone from every row a reviewer reads, and the program
guesses the origin as well as before, because what a pre-pass finding claims
and how it is worded still differ from a model's. The view removes the one
cue that told a reader the origin outright. It does not make the sheet blind
to origin.

What protects a reading by origin is therefore procedure, not the view: the
attestation asks whether a claim was read outside the view; each rater's
origin guess is frozen by `reconcile lock` together with the verdicts; and
the report has a table, empty until someone has judged and guessed, of
verdicts by whether the reviewer identified the origin.

## What the script does with verdicts

It refuses ids outside the sample, codes outside the table, verdicts without an
auditor and duplicates. Per auditor and cell it reports the stratum-weighted
estimate of the number of false positives under each code with a standard error
(finite-population correction; strata with no verdict are listed as uncovered
and contribute nothing), and Cohen's kappa for each pair of auditors on shared
items. It does not rescore any episode. Repricing a registered contrast from
audit verdicts is a decision for a new DECISIONS entry (reversal clauses of D057
and D058), not something a rebuild does on its own.

## Limits

- The sample is of false positives only. It says nothing about missed defects
  or about true positives that are right for the wrong reason.
- "A competent reviewer would raise it" is a judgment. The second-rater
  subsample exists to measure how stable that judgment is.
- The worlds are synthetic. A defensible flag on generator texture is a finding
  about the generator as much as about the agent.
- Recurrence across agent cells is reported but is weak evidence: the cells
  share a model family and a pre-pass.
- Blinding is partial. The sheet omits arm, model and category, but shows the
  claim text verbatim, and a finding handed over by a deterministic pre-pass
  can name the rule that produced it.
  How partial is measured by a program in
  `results/v22/fp_audit/blinding/BLINDING_AUDIT.md` (D092): read it before
  comparing verdicts on pre-pass findings with verdicts on the model's.
  The blind view (D099) removes the rule's name from what a reviewer reads
  and leaves the rest; `results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.md`
  shows the program's guess of origin is not lower for it. A comparison of
  verdicts by origin is not blind and must be labelled so.
- The `deepseek` cell is partial and is in the population for completeness.
