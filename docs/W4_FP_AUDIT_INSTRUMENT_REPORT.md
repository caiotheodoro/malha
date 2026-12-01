# Wave-4 lane `fp-audit-instrument`: what was added, run and not run (D092)

No verdict was entered and no reviewer has used the tool or recorded a guess.
Counts are in the generated files named below, not here.

The wave-3 lane (D082) delivered the review program, the readiness check, the
practice set and the reconciliation lock, and the wave-3 verifier found them
in order. This lane took the two residuals D082 named as limits.

## Added

- **A committed record of a complete live image check.**
  `scripts/fp_review.py readiness --pool <scratch> --receipt [--packet <dir>]`
  writes `results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.{json,md}`. Offline,
  `readiness` now fails if that record is missing, incomplete or stale against
  the committed evidence.
- **A check of the reading packet** (`packet_check` in the same script), run
  as part of the record when `--packet` is given.
- **A measurement of blinding.** `scripts/fp_blinding_audit.py` and
  `results/v22/fp_audit/blinding/BLINDING_AUDIT.{json,md}`; a `guess` command
  for reviewers, to be used after attesting.
- Tests: `tests/test_v22_fp_blinding.py`, five tests added to
  `tests/test_v22_fp_instrument.py`. Makefile targets `fp-live-receipt` and
  `fp-blinding`. One line in `scripts/rebuild_v22.sh`.

## What the blinding measurement says

Read `BLINDING_AUDIT.md`. In words: from the columns of the sheet a simple
classifier tells pre-pass findings from model findings far better than the
baseline, and the form of the claim is enough; the arm is guessed less well and
partly from pool and noise level alone. The sheet should be described as not
blind to origin. This is a finding about the instrument. It is not a result
about any arm and it does not say that a reviewer's verdicts will be biased.

## Side effects of adding a decision entry

`paper/tables/provenance_macros.tex` and
`results/provenance/tag_statement.json` were regenerated for the new last
decision. Another lane that adds a decision entry will conflict on these
generated files and on the entry number; regenerate after merging rather than
picking a side. What else was regenerated, and what was run, is in the
sections below.
