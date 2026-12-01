# Wave 6, lane `fp-blind-review-protocol-close` — report

Decision entry: D116. Branch: `hillclimb/w6/malha-fp-blind-review-protocol-close`,
from `hillclimb/w5-integrated-malha`. No human verdict or guess was created,
and none from a program is committed.

The wave-5 verifier report had no blocking finding; "no human FP verdict" is
listed there as open by design. This lane closes the part of it a program can
close.

## What changed

| | |
|---|---|
| `scripts/fp_protocol.py` | new: issued pin, handouts, role packets and their check, dry run, closure, verify |
| `scripts/check_v22_fp_verdicts.py` | one more error: a `dryrun_` or `fixture_` id in the repository's verdict directory |
| `results/v22/fp_audit/protocol/` | `ISSUED_PIN.json`, `PROTOCOL_MANIFEST.json`, `README.md`, four handouts, `DRY_RUN.json`, `DRY_RUN.md` |
| `tests/test_v22_fp_protocol.py` | new |
| `Makefile` | `fp-protocol`, `fp-protocol-check`, `fp-dry-run`, `fp-role-packet`, `fp-close` |
| docs | `FP_AUDIT_INSTRUMENT.md` (section, table row, limit), `FP_AUDIT_REVIEWER.md` (a rater no longer runs the estimator; reconciliation goes through the lock), two READMEs, D116 |

Not changed: every issued file, `scripts/fp_review.py`, the estimator, the
blind view, the two blinding reports, `scripts/rebuild_v22.sh`.

## What it shows, and what it does not

Read `results/v22/fp_audit/protocol/README.md` and `DRY_RUN.md`.

- Shown: the steps connect from the first screen of the review loop to the
  estimator, and each gate refuses the attempts listed in the dry-run record.
- Shown: the issued files are the ones of the wave-5 head, by blob id.
- Not shown: anything about a claim, an arm, or the instrument in a person's
  hands. The dry run's codes are a hash and are not recorded.
- Not done: a role packet with real scan images. No world was regenerated in
  this lane (shared machine); `make fp-role-packet` does it and verifies it.

## For the integrator

- Another wave-6 lane may also have taken D116. On merge, renumber one, set
  `DECISION` in `scripts/fp_protocol.py`, run `make fp-protocol`, and rebuild
  the decision-range macro and tag statement
  (`scripts/provenance_consistency.py build`).
- A lane that edits `docs/FP_AUDIT*.md` or a script listed in
  `INSTRUMENT_FILES` makes the protocol files stale: rerun `make fp-protocol`
  (the dry run takes a few minutes on a loaded machine).
- `fp_protocol.py` is not a step of `scripts/rebuild_v22.sh`, so
  `results/v22/WRITERS.json` is untouched.

## Left open

- No reviewer has used the instrument. No verdict, no guess, no closure.
- The origin of a claim is still guessable from the sheet (D092, D102).
