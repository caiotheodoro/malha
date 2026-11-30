# Completed audit sheets

Empty on purpose: no false positive of an agent arm has been judged by a person.

To record an audit, copy `../sheets/sheet_primary.csv` (or `sheet_reliability.csv`
for a second rater) to `<auditor>.csv` in this directory, fill `verdict`,
`evidence_checked`, `auditor` and `date` on the rows judged, and rerun
`uv run python scripts/build_v22_fp_audit.py`. Rows with a blank verdict are
ignored. The codes and the procedure are in `docs/FP_AUDIT.md`. Do not open
`../sheets/key.csv` before the sheet is filled.

A model's judgment is not a hand audit (AGENTS.md rule 7). Do not place
model-produced verdicts here.
