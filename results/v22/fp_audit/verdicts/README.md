# Completed audit sheets

Empty on purpose: no false positive of an agent arm has been judged by a person.

To record an audit, copy `../sheets/sheet_primary.csv` (or `sheet_reliability.csv`
for a second rater) to `<auditor>.csv` in this directory, fill `verdict`,
`evidence_checked`, `auditor` and `date` on the rows judged, and rerun
`uv run python scripts/build_v22_fp_audit.py`. Rows with a blank verdict are
ignored. The codes and the procedure are in `docs/FP_AUDIT.md`. Do not open
`../sheets/key.csv` before the sheet is filled.

Read claims through the review tool or the blind packet, not in the CSV
(D102, `../blind_view/README.md`); the attestation asks whether you did.

A model's judgment is not a hand audit (AGENTS.md rule 7). Do not place
model-produced verdicts here.

Reviewer guide: `docs/FP_AUDIT_REVIEWER.md`. Evidence sheets for the sampled
items: `../evidence/INDEX.md`. `uv run python scripts/check_v22_fp_verdicts.py
--template <id>` starts a sheet with its attestation, and the same script
without arguments checks every sheet filed here (D071).

Guided entry at a terminal (D082): `uv run python scripts/fp_review.py review
--auditor <id>`; it writes `<id>.csv` and a session log `<id>.session.jsonl`
here. Reconciliation worksheets go to `../reconciliation/`, never here: every
CSV in this directory is read by the estimator as an independent sheet.

Order (D110): a rater's steps are on `../protocol/HANDOUT_first.md` or
`HANDOUT_second.md`. The estimator is run by the coordinator after
`scripts/fp_protocol.py close`; `scripts/fp_protocol.py verify` fails if the
committed estimate holds verdicts no closure covers. A sheet whose id starts
with `dryrun_` or `fixture_` is a program's placeholder and is an intake
error in this directory.
