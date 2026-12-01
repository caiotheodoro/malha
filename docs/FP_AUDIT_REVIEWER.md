# Reviewer guide — the false-positive hand audit (D064, D071)

For the person who judges the sampled false positives. The method, the sample
and the estimator are in `docs/FP_AUDIT.md`; this page is only how to do the
judging. Nobody has done it yet: `results/v22/fp_audit/verdicts/` holds no
completed sheet.

**The guided way (D082).** `scripts/fp_review.py` takes you through the items
one at a time at a terminal and writes your CSV for you: `rehearse` to practise
on items outside the sample (no verdict is asked), `review --auditor <your-id>`
to judge, `attest` to sign. Workflow: `docs/FP_AUDIT_INSTRUMENT.md`. Editing
the CSV by hand, as described below, remains valid; the rules are the same.

**After you attest (D092).** `uv run python scripts/fp_blinding_audit.py guess
--auditor <your-id>` shows each claim you judged once more and asks whether you
believe a rule pre-pass or a model produced it, or cannot tell. It measures how
blind the sheet was. It changes no verdict and is not available before your
attestation is signed. Answer what you believed while judging; do not look
anything up. If a second rater shares items with you, guess before
`reconcile lock`: the lock freezes your guess file with your sheet, and the
command is refused afterwards (D102).

## Who may judge

A person. A model's reading of a claim is not a hand audit (AGENTS.md rule 7),
and a sheet filled by a program or copied from a model's output must not be
filed. If you used a model for anything while judging (translation, a
summary), say so in the attestation; the checker reports it with the audit.
The evidence sheets are written by a program that copies records; it does not
judge, and its "found / not found" table is a string match, not a verdict.

## What you may open, and what you may not

Open, for the world named on the row:

- `efd_contrib.txt`, `ecd.txt`, `postings.jsonl`, `docs/nfe/*.xml`,
  `docs/scans/*.png`, `docs/ocr/*.json` — the files the agent had;
- the evidence sheet of the row, as the review tool shows it (`s` at a step)
  or as the blind packet shows it (D102, below);
- `taxonomy.json` and this guide.

Do not open before your last verdict:

- `results/v22/fp_audit/sheets/key.csv` and `fp_population.jsonl` (they name
  the arm and the mechanical category);
- a world's `defects.json`, `truth/` or `world.json` (they name what was
  injected). The verifier already scored the claim as matching no injected
  defect; the audit asks whether the claim is nonetheless true and reasonable,
  and that question is answered from the records.

If you opened one of them, keep going and say so in the attestation.

**Read claims in the blind view (D102).** When the pipeline hands a finding
over it writes a label in front of the finding's text. The label says nothing
about the world and you do not need it. The review tool and the blind packet
show every claim without it. The issued files still carry it: your own CSV,
`results/v22/fp_audit/sheets/sheet_*.csv`, the committed sheets under
`results/v22/fp_audit/evidence/sheets/` and a packet built with
`build_v22_fp_evidence.py --packet`. Do not read claims there. If you did,
keep going and answer yes to the last question of `attest`; the checker
reports it with the audit (W10) and it is not an error.

## Setup

```bash
# 1. the worlds of the sample, regenerated and checked against the committed hashes,
#    and a local reading packet with the scan images next to each sheet
make tesseract5 && export MALHA_TESSERACT_CMD=$PWD/.tools/tesseract5/bin/tesseract
uv run python scripts/build_v22_fp_evidence.py --pool <scratch> --check
uv run python scripts/fp_blind_view.py packet --pool <scratch> --out <scratch>/packet

# 2. your copy of the sheet and an unsigned attestation
uv run python scripts/check_v22_fp_verdicts.py --template <your-id>
```

Step 1 stops if a regenerated world differs from the committed manifest; do
not judge against a world that did not reproduce. The second command writes
the packet in the blind view and checks it (every page is the sheet as shown,
every image has the recorded hash). Open `<scratch>/packet/index.html`, or
press `s` in the review tool and open
the PNGs from `<scratch>/<slice>/<noise>/seed<seed>/docs/scans/`. Mind the
noise level on the row: the same seed has a different scan at each level, and
the claim was made about the one named.

## Per item

Work in `audit_order`. For each row:

1. Read the claim: class, citations, detail. Rows without detail text are
   judged on class and citations alone.
2. Read every cited record on the evidence sheet. Where a citation is marked
   *not found*, look in the file yourself before concluding anything: the
   program resolves the forms of key it knows, and a claim about an absent
   record (a gap in a numbering) cites something that is rightly not there.
3. For a cited scan, open the image. The OCR text on the sheet is what a
   program read and it is wrong often enough at the noisy levels to matter.
4. Read the linked records (same document number, not cited). They are where
   a ledger-versus-document comparison is usually settled.
5. Decide, in this order:

   | step | question | if yes |
   |---|---|---|
   | a | Can the stated facts not be checked at all from the world's files (illegible scan, the record needed is not part of the world)? | `undecidable` |
   | b | Is a stated fact absent from, or contradicted by, the records? | `false_claim` |
   | c | The facts hold. Do they amount to an actual irregularity in the books (the records are inconsistent, or break the rule the class names)? | `real_defect_mislabelled` |
   | d | No irregularity. Would a competent reviewer still raise it for follow-up on these facts? | `true_fact_defensible_flag` |
   | e | Otherwise | `true_fact_not_a_defect` |

   When a claim states several facts and only some hold, judge the facts the
   claimed class rests on, and name in `notes` the ones that fail.
   `real_defect_mislabelled` and `true_fact_defensible_flag` count as
   defensible in the estimate; both need a note naming the record that shows
   it, because they are the codes that move the result in the agent's favour.
   `undecidable` needs a note saying what is missing.
6. Fill `verdict`, `evidence_checked` (the files and document numbers you
   actually opened, and "image" where you opened a scan), `auditor` (your id,
   equal to the file name), `date` (YYYY-MM-DD) and `notes`. Leave the other
   columns as issued.

Some claims recur in the sample (same world, same class, same citations,
made by more than one run). Judge each on its own text; if two get different
codes, the checker asks you to look again, and a note explaining the
difference is a sufficient answer.

## Finishing

```bash
uv run python scripts/check_v22_fp_verdicts.py            # errors must be fixed
uv run python scripts/check_v22_fp_verdicts.py --strict   # warnings listed as failures
```

Do not run the estimator (`scripts/build_v22_fp_audit.py`) yourself, and do
not reread `results/v22/fp_audit/REPORT.md` between your first verdict and
the closure of the review (D116). The estimate prints results by experimental
cell, and you have still to say which origin you believed each claim had. The
coordinator runs it after `scripts/fp_protocol.py close`. Your steps in order,
and what you must not do meanwhile, are on one page:
`results/v22/fp_audit/protocol/HANDOUT_first.md` or `HANDOUT_second.md`.

Fill the attestation `verdicts/<your-id>.attest.json` truthfully; a judged
sheet without one is an error. Errors are things that make the sheet unusable
(an altered claim, an unknown code, a missing date). Warnings are prompts to
look again or to write a note; a warning is not a statement that your verdict
is wrong, and you should not change a verdict to silence one. A partial sheet
is valid: unjudged rows are ignored and the report says how many were judged.

A second rater judges `sheet_reliability.csv`
(`--template <id> --sheet reliability`) without seeing the first rater's
sheet, from a packet that holds the reliability items only
(`scripts/fp_protocol.py packet --role second`, D116). The two sheets are
frozen with `scripts/fp_review.py reconcile lock` before the two people talk;
`reconcile open` then lists the items judged differently, with blank
resolution columns to fill together. The reported κ is computed on the
independent verdicts as locked, before any discussion. (`--disagreements
out.csv` of the checker writes the same list without a lock; use it to look,
not to reconcile.)

## What the checker verifies

| | |
|---|---|
| errors | columns and rows equal the issued sheet; issued columns unaltered; code in the codebook; `auditor` equals the file name and does not name a model or program; ISO date; `evidence_checked` filled; attestation present, complete, for this sheet, `judged_by_a_person` true |
| W01 | `evidence_checked` names none of the cited files or document numbers |
| W02 | a scan is cited and `evidence_checked` does not say the image was opened |
| W03 | `false_claim` although every citation resolves and every token is in a cited record, without a note |
| W04 | a "facts are right" code although a citation did not resolve or a token is nowhere in the world, without a note |
| W05 | a code that needs a note has none |
| W06 | the same claim got different codes from one auditor |
| W07 | rows judged out of order |
| W08 | text on a row without a verdict |
| W09 | the attestation discloses model assistance or an opened key |
| W10 | the attestation says a claim was read outside the blind view (D102) |

W03, W04 and W06 use the program's string matches as a prompt. They never
set, change or score a verdict.
