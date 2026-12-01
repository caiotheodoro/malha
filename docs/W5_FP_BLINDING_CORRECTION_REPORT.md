# Wave 5, lane `fp-blinding-correction` — report

Decision entry: D102. Branch: `hillclimb/w5/malha-fp-blinding-correction`,
from `hillclimb/w4-integrated-malha`. No human verdict or guess was created.

## What the blinding audit had found

D092 (`results/v22/fp_audit/blinding/BLINDING_AUDIT.md`) measured that the
origin of a sampled false positive can be guessed from the blind sheet. It
changed nothing about what a reviewer reads.

## What was wrong with the instrument

The environment writes a label in front of a finding it hands over
(`src/malha/env/env.py`, frozen): a rule identifier, a rule-set name, or the
mark of a confirmed warning. The label was shown to the reviewer on the review
screen, in the paged evidence sheet, in the reading packet and in the origin
question. It says where a finding came from, which is the thing the sheet is
supposed to hide, and says nothing a verdict needs.

## What changed

| | |
|---|---|
| `scripts/fp_blind_view.py` | the view: the label removed from the front of the claim text, one function for every row; the committed view and its `--check`; the blind packet and its check |
| `scripts/fp_blind_view_audit.py` | the D092 guess repeated on the view, beside the D092 numbers; the same inside classes both origins use; the prepared table of verdicts by whether the origin was identified |
| `scripts/fp_review.py` | item screen and paged sheet show the view; session log records it; fourth attestation question; `reconcile lock` freezes origin-guess files, `check` fails if one changes, `--allow-no-guess` is recorded (R04) |
| `scripts/fp_blinding_audit.py` | `guess` shows the view and is refused after a lock that names the reviewer; the measurement code is untouched |
| `scripts/check_v22_fp_verdicts.py` | attestation key `read_a_claim_outside_the_blind_view`; warning W10 |
| `results/v22/fp_audit/blind_view/` | sheets in the view, manifest, audit report |
| `tests/test_v22_fp_blind_view.py` | new; fixtures of two older test files gained the new attestation answer and placeholder guess files |
| docs | `FP_AUDIT.md`, `FP_AUDIT_INSTRUMENT.md`, `FP_AUDIT_REVIEWER.md`, three READMEs, D102 |

Not changed: the issued sheets, key, population, evidence, evidence sheets,
readiness files, live image record and the D092 report. A verdict is still
filed on the issued row.

## What it achieved, and what it did not

Read `results/v22/fp_audit/blind_view/BLIND_VIEW_AUDIT.md`.

- Achieved: no label word is left in any sheet row or evidence sheet a
  reviewer is shown. The one cue that states the origin outright is gone.
- Not achieved: the program guesses the origin as well on the view as on the
  issued sheet. What a rule's finding claims, what it cites and how it is
  worded differ from a model's, and that is the claim; it cannot be withheld
  from the person judging it. The sheet is still not blind to origin.
- Not known: whether removing the label changes what a person notices. The
  guesser counts a label as a few words. Only reviewers' guesses can say.

So a comparison of verdicts by origin stays unblinded, and the docs say so.
What the lane adds for that reading is procedural: the disclosure question,
the frozen guesses, and the table that will show verdicts by whether the
origin was identified.

## Checks run

See the commit message and the lane's final report for the commands and their
outcomes; this file holds no number.

## Left open

- No reviewer has used the instrument. No verdict, no guess.
- The live image record was not re-observed; the evidence it fingerprints is
  unchanged, so it is not stale.
- A sibling lane may also have taken the number D102. On merge, renumber one
  and rebuild `paper/tables/provenance_macros.tex` and
  `results/provenance/tag_statement.json`
  (`scripts/provenance_consistency.py build`).
- Making the claims look alike across origins (for example paraphrasing them
  into one register) would alter the thing under audit. It was not done and
  would need its own entry.
