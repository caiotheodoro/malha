# The review instrument for the false-positive hand audit (D082)

Method, sample and estimator: `docs/FP_AUDIT.md` (D064). What a reviewer may
open and the decision order: `docs/FP_AUDIT_REVIEWER.md` (D071). This page is
the tool that takes a person through it: `scripts/fp_review.py`. It asks,
records and checks. It never judges, and nobody has judged anything yet:
`results/v22/fp_audit/verdicts/` and `reconciliation/` hold only their READMEs.

Counts quoted nowhere on this page: they are in
`results/v22/fp_audit/instrument/READINESS.md` (generated) and
`results/v22/fp_audit/rehearsal/REHEARSAL_MANIFEST.json`.

## The steps, in order

| step | who | command | writes |
|---|---|---|---|
| 1. Is the evidence complete? | program | `fp_review.py readiness` (`--check` in the rebuild) | `instrument/READINESS.{json,md}`, `checklists.jsonl` |
| 2. Are the images the ones the evidence was built from? | program, needs regenerated worlds | `fp_review.py readiness --pool <scratch>` (`--receipt` to record a complete run, D092) | with `--receipt`: `instrument/LIVE_IMAGE_CHECK.{json,md}` |
| 3. Practice | each reviewer | `fp_review.py rehearse --pool <scratch>` | a log under `results/generated/` (gitignored) |
| 4. First rater | person | `fp_review.py review --auditor <id> --pool <scratch>` | `verdicts/<id>.csv`, `<id>.session.jsonl` |
| 5. Second rater, without seeing step 4 | another person | `fp_review.py review --auditor <id2> --sheet reliability --pool <scratch>` | `verdicts/<id2>.csv`, … |
| 6. Attestation | each person | `fp_review.py attest --auditor <id>` | `verdicts/<id>.attest.json` |
| 6b. Which origin did you believe each claim had? (D092) | each person, after attesting | `fp_blinding_audit.py guess --auditor <id>` | `blinding/<id>.origin_guess.csv` |
| 7. Intake check | program | `check_v22_fp_verdicts.py --strict` | — |
| 8. Freeze the independent sheets | program | `fp_review.py reconcile lock --a <id> --b <id2>` | `reconciliation/<id>__<id2>.lock.json` |
| 9. Discuss the disagreements | both people | `reconcile open`, fill the worksheet | `reconciliation/…worksheet.csv` |
| 10. Check the reconciliation | program | `fp_review.py reconcile check --a <id> --b <id2>` | `reconciliation/…reconciliation.json` |
| 10b. Close (D110) | program | `fp_protocol.py close --a <id> --b <id2>` | `reconciliation/<id>__<id2>.closure.json` |
| 11. Estimate, after the closure | program | `build_v22_fp_audit.py`, then `fp_protocol.py verify` | `fp_audit.json`, `REPORT.md` (D064) |

`fp_review.py status` shows progress per filed sheet as counts. It prints no
code, so the second rater can run it.

Worlds for steps 2–5:

```bash
make tesseract5 && export MALHA_TESSERACT_CMD=$PWD/.tools/tesseract5/bin/tesseract
uv run python scripts/build_v22_fp_evidence.py  --pool <scratch> --check   # the sample's worlds
uv run python scripts/build_v22_fp_rehearsal.py --pool <scratch> --check   # the practice worlds
```

## Readiness

`readiness` reads the blind sheet, the evidence records and the evidence sheet
files, and for each sampled item reports a **gap** when: there is no evidence
record; the claim on the sheet is not the claim the evidence was built for
(hash); world, noise or class differ; the sheet file is missing; the evidence
does not cover the row's citations one for one; a resolved record shows no
line; a resolved scan has no image hash. It also runs the D071 offline check
and requires every item of the second rater's sheet to be on the primary one.

It then says what judging each item requires, as a tier (the sheet alone; a
scan image from the regenerated world; the world's files, because a citation
was not found or something was cut) and as a list of actions. These describe
the reviewer's work. They are counted over all items together, are not broken
down by arm, and say nothing about whether a claim is right.

The blinding line counts rows whose verbatim claim text contains an arm or
model name. The names come from the cell names in `fp_audit.json`; the key is
not opened.

`--pool` adds the one check that needs worlds: each scan image the evidence
names exists in the regenerated world and has the recorded SHA-256. The review
loop repeats that comparison per item and prints the result beside the path.

## A complete live check, recorded (D092)

`readiness --pool <scratch> --receipt` does the image comparison for the
sample and the practice set on a complete pool and writes what it compared to
`instrument/LIVE_IMAGE_CHECK.json` and `.md`: per set, the worlds whose hash
equals the committed pool manifest, the image references and how many were
identical, the hash of the image list and of the evidence file, and the
Tesseract and Python versions. A world that is missing is generated first; a
world or an image that differs stops the run and nothing is written. With
`--packet <dir>` the reading packet built by `build_v22_fp_evidence.py
--packet` is checked too: one page per item, each image present with the
recorded hash, no key, population or truth file, no arm or model name on a
page. The packet itself stays local.

From then on `readiness`, with or without `--check`, fails when the record is
missing, incomplete or about evidence other than the committed one. That is
all it can say offline: it does not look at an image. The record is one run on
one machine. A reviewer still runs `readiness --pool` on their own pool, and
the review loop still compares each image as it is shown.

## How blind the sheet is (D092)

The sheet hides arm, model and mechanical category and shows the claim
verbatim. `scripts/fp_blinding_audit.py` measures what that leaves, in two
ways, and neither needs a verdict.

- **A program guesses.** From the columns a reviewer sees, a naive Bayes
  classifier guesses whether a finding was handed over by the deterministic
  pre-pass or originated with the model, and which arm produced it. Every item
  is guessed by a model fitted without any item of its world. The report
  (`results/v22/fp_audit/blinding/BLINDING_AUDIT.md`) gives accuracy against
  always answering the most common class, for four nested sets of columns, with
  a permutation test. It names no cue and no item, so it can be read by a
  reviewer. The script opens `sheets/key.csv`; `fp_review.py` still does not.
- **The reviewer guesses.** After the signed attestation, `guess --auditor
  <id>` shows each judged claim again and asks: rule pre-pass, model, or cannot
  tell. The answers go to `blinding/<id>.origin_guess.csv`, which the estimator
  does not read, and the report gives Bang's blinding index per true origin.
  The command is refused before the attestation is signed, so a guess cannot
  come before a verdict.

Read the report before reading verdicts by origin. Where the program guesses
the origin well, a difference between verdicts on rule-made and model-made
claims may carry the reviewer's expectation, and the audit cannot separate the
two. The estimate of D064 is by cell and code and does not change.

## Checklist

One list per item, generated from its evidence
(`instrument/checklists.jsonl`; `fp_review.py checklist --item <n>` prints
it): read the claim; one step per citation — read the printed record, open the
image, or search the file by hand where the program found nothing; read the
linked records; check by eye the parts of the claim no string match found; go
down the decision order. Steps for linked scans and for repeated claims are
optional. No step text names a verdict code.

In `review` each step is asked and the answer (y/n) goes to the session log.
`evidence_checked` is proposed from the steps answered y and the person keeps
or replaces it. A step answered n contributes nothing, so the D071 warnings
W01 and W02 still fire for an item whose records were not opened.

## Rehearsal: the loop without a verdict

A reviewer who has never seen an evidence sheet should not meet one for the
first time on an item that counts. Practising on sampled items would mean
reading a claim and judging it later. So:

- **Practice items are outside the sample.**
  `scripts/build_v22_fp_rehearsal.py` takes false positives that are not in the
  D064 sample and whose world (pool, seed) no sampled item uses, ranks them by
  SHA-256 over a fixed seed string, takes the first few, and builds their
  evidence with the D071 functions. The practice sheet has no verdict column.
  The sample, the key and the estimate are untouched (a test reruns
  `build_v22_fp_audit.py --check`).
- **`rehearse` asks for no verdict.** It walks the checklist and asks two
  questions about the instrument: was anything missing from the sheet, was any
  step unclear. An answer that contains a verdict code is refused. The log
  goes to `results/generated/fp_rehearsal/`, which is gitignored; it is
  feedback on the tool, not data about any claim.
- **A person cannot rehearse on the sample.** `rehearse --set sample` is
  refused without `--auto`.
- **`rehearse --auto`** is a program taking every item (of either set) through
  the same rendering and checklist, answering nothing. It is how the rebuild
  shows the loop reaches every item. It is not a rehearsal by a reviewer and
  no reviewer has rehearsed.

## Review

At a terminal, in the issued order, one item at a time: the claim, the path of
the evidence sheet (`s` pages it), the world directory and each image with its
hash comparison, the checklist, then the verdict. The person types the letter
of the decision-order step they stopped at, or the code; the program echoes
the code and records it only on `y`. There is no default and no suggestion.
Each item is saved as it is finished; `q` stops and a later run resumes at the
first unjudged row. `--item <n>` re-judges one row and the session log records
that a revision happened.

`review`, `attest` and a person's `rehearse` refuse to start unless stdin and
stdout are a terminal. That stops a pipeline from filling a sheet by accident.
It does not prove a person typed; the attestation is the statement, and it is
the person's.

## The blind view (D102)

D092 found the origin guessable. One of the things that gives it away is put
there by the pipeline, not by the claim: a label in front of a handed-over
finding (rule identifier, rule-set name, confirmed-warning mark).
`scripts/fp_blind_view.py` defines what a reviewer is shown instead.

- **One function, every row.** `blind_detail` takes the label off the front
  of the claim text and returns any other text unchanged. It reads the text
  only. It never opens the key or the population, and `fp_review.py` imports
  it and still nothing that does.
- **Where it is shown.** The item screen of `review`, `rehearse` and
  `checklist`; the evidence sheet paged with `s` (the committed sheet with the
  quoted claim replaced, nothing else); the origin question of
  `fp_blinding_audit.py guess`; the blind packet. The screen no longer prints
  the path of the committed sheet.
- **What is filed.** The issued row, claim text as issued. The tool writes
  it; the checker and the estimator are unchanged. Each event of the session
  log records the view the item was shown in (`claim_view`).
- **Committed.** `results/v22/fp_audit/blind_view/`: the three sheets in the
  view (issued columns only, so they cannot be filed), and a manifest with
  source and output hashes and the count of label words left, which must be
  zero. It lists no changed row: that would be a list of origins.
  `make fp-blind-view` fails if any of it is stale or a label word is left in
  a sheet, an evidence sheet as shown, or a checklist.
- **Packet.** `fp_blind_view.py packet --pool <scratch> --out <dir>` writes
  the D071 reading packet with every page in the view, then checks it:
  everything the D092 packet check asks, and that every page is the sheet as
  shown and carries no label word. `packet-check --packet <dir>` repeats the
  check; a D071 packet fails it.
- **Attestation.** A fourth question: did you read a claim other than as the
  tool or the blind packet showed it. Yes is a disclosure (W10), not an error.
  An attestation without the answer is unanswered, which is an error.
- **What it leaves.** `scripts/fp_blind_view_audit.py` repeats the D092 guess
  on the view with the D092 guesser unchanged and prints it beside the D092
  numbers, overall and inside the claimed classes that both origins use
  (`blind_view/BLIND_VIEW_AUDIT.md`). The label words go to zero; the
  program's guess of origin does not fall. The view removes a label, not the
  difference between a rule's finding and a model's. The report also holds
  the table of verdicts by whether the reviewer identified the origin, which
  is `not_done`.

## Two raters

The second rater's sheet is the reliability subsample. The tool never shows
one rater another's sheet, and `status` prints counts only.

1. **Lock before talking.** `reconcile lock` requires both sheets to pass the
   intake check with no error and (unless `--allow-partial`, which the lock
   records) both to have judged every item of the reliability sheet. It writes
   the SHA-256 of both sheets and both attestations, the shared and the
   disagreeing ids, and the table of independent code pairs. A lock is never
   rewritten. Since D102 it also wants each rater's origin-guess file and
   records its SHA-256: a guess made after the two have talked says what they
   told each other, not what the sheet gave away. `--allow-no-guess` locks
   without one; the lock names who had none, `check` warns (R04), and the
   `guess` command is refused for both raters from then on.
2. **Worksheet.** `reconcile open` writes the disagreements with both codes,
   both notes and blank resolution columns. It lives under `reconciliation/`;
   the estimator reads only `verdicts/*.csv` and so never sees it.
3. **Check.** `reconcile check` fails if either sheet's hash differs from the
   lock, if a guess file was added, changed or removed after the lock, if a row or an issued column of the worksheet was changed, if a
   resolved code is outside the codebook, if `resolved_by` is a single rater
   (it must name both, or a third person who adjudicated) or names a model, if
   the date precedes the lock, or if a resolution has no note. An item may be
   left unresolved (R03). It warns when a resolved code is neither rater's
   (R01) and when every resolution went to the same rater (R02).

**What the numbers are computed from.** κ and the stratum-weighted estimate of
D064 use the independent sheets as locked. Reconciliation does not edit them.
The report counts how many disagreements were resolved, toward whom, and how
many crossed the line between the codes that count as defensible and those
that do not. The resolved codes are not fed to `build_v22_fp_audit.py`; an
estimate from consensus codes would be a new analysis and needs its own
DECISIONS entry.

## The protocol as one thing (D110)

`scripts/fp_protocol.py` holds what the steps above did not hold between them.
Its files are under `results/v22/fp_audit/protocol/`; the generated
`README.md` there has the step table with the gate a program holds at each
step, and no count is repeated here.

- **Issued files are pinned.** `ISSUED_PIN.json` has the SHA-256 and the git
  blob id of the sheets, the key, the population, the evidence, the practice
  set, the checklists, the blind view and the live image record, and one hash
  per directory of evidence sheets. The build does not rewrite an entry that
  differs; it fails. `--reissue D### --reason <text>` moves the pin and keeps
  the old one in the file. The key is hashed as bytes, never parsed.
- **One page per person.** `HANDOUT_first.md`, `HANDOUT_second.md`,
  `HANDOUT_adjudicator.md`, `HANDOUT_coordinator.md`: the person's steps in
  order, and what they must not do. A rater does not run the estimator or the
  two blinding reports between the first verdict and the closure: those print
  results by cell, and the origin guess comes after the verdicts.
- **One packet per rater, checkable anywhere.** `packet --role first|second
  --pool <scratch> --out <dir>` writes the blind packet for that rater's sheet
  with the handout; the second rater's holds the reliability items only.
  `packet-verify --role <role> --packet <dir>` compares every file with what
  the committed evidence says it must be (a page is the evidence sheet in the
  blind view; an image's hash is the one the evidence recorded) and needs no
  world. The manifest holds one digest per role and no per-page hash.
- **A dry run of every step.** `dry-run` takes two placeholder raters through
  review, attestation, guess, intake, lock, worksheet, check, closure and the
  estimator in a temporary directory, and tries what each gate must refuse.
  The codes are a hash of a fixed string and the item id. `DRY_RUN.json`
  records which stages completed and which attempts were refused; it holds no
  code, tally, agreement statistic or estimate. The intake checker rejects the
  dry run's and the test fixtures' rater ids in the repository's verdict
  directory.
- **Closure.** `close --a <id> [--b <id2>]` rechecks the pin, the intake
  check, the lock, the guesses and the reconciliation check, and writes one
  record with the hash of every file of the review, the protocol hash, each
  rater's disclosures and how many judged rows have no session event (a CSV
  filled by hand is valid and is counted). It is never rewritten. One rater
  closes without a lock, needs a guess file, and the record says there is no
  agreement statistic.
- **Order.** `verify` reads where the review stands (`not_started`,
  `in_progress`, `closed`) and fails when a file changed after its closure,
  when a dry-run file sits in the repository, or when the committed
  `fp_audit.json` holds verdicts of a rater no closure covers.

## Limits

- Nothing here has been used by a reviewer. The loop is tested with scripted
  input and placeholder codes in temporary directories; that shows the files
  it writes are well formed, not that the instrument is usable or unbiased in
  a person's hands. The rehearsal step exists to find that out.
- The checklist and the proposed `evidence_checked` make it easy to answer y.
  A y is the person's statement, as the attestation is.
- The decision-order letters put `undecidable` first, as the D071 guide does.
  If completed sheets suggest the order steered verdicts, D071's reversal
  clause applies.
- Practice items are few and are not a sample of anything. They come from
  worlds without sampled items, which are not the same mix of noise levels and
  classes as the sample.
- The lock is a hash in a file. It shows that a sheet changed after the lock,
  not that the two people did not talk before it.
- The blinding measurement is a program's. Its accuracy is a floor on what
  the sheet gives away, and it does not show that a person notices the same
  thing or that noticing moves a verdict. No reviewer has recorded a guess.
- The blind view keeps a label from the reader and nothing more. A reviewer
  who opens the issued files sees it; the attestation asks, and cannot check.
  The guess lock is a hash, like the verdict lock.
- The pin, the packet digest and the closure are hashes. They show that
  bytes are the expected ones or changed; they do not show what a person read
  or whether two people kept apart. The dry run shows the steps connect on
  placeholder codes and says nothing about a person using them.
- The live record says one regeneration reproduced the images. It does not
  show that another machine or Tesseract build does.
- The image comparison needs regenerated worlds and a Tesseract 5 binary for
  the noisy ones; without `--pool` the tool says so on every item.
