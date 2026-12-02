#!/usr/bin/env bash
# Regenerate every v2.2 analysis artifact, table and figure from the lane outputs.
# Run from the repo root. No API call, no world generation. See docs/DECISIONS.md D054.
set -euo pipefail
PY=${PY:-.venv/bin/python}
$PY scripts/integrate_v22.py merge
$PY scripts/build_v22_contrasts.py
$PY scripts/build_v22_tables.py \
  --episodes results/v22/episodes_v22.jsonl --episodes results/v2/episodes_v21.jsonl \
  --default-pool legacy_v2 \
  --expect-seeds v22=601-660 --expect-seeds v22_subtle=701-730 --expect-seeds legacy_v2=501-530 \
  --contrasts-json results/v22/analysis_contrasts.json --allow-incomplete --out-dir results/v22
$PY scripts/build_v22_registered.py
$PY scripts/build_v22_posthoc.py
# H5 by defect class, the date-format split and the texture false positives (D058)
$PY scripts/build_v22_h5.py
# post hoc sensitivity of the s.9.3 texture count to its definition (D063)
$PY scripts/build_v22_texture_fp.py
# agent false positives: population, audit sheets, post hoc bound (D064)
$PY scripts/build_v22_fp_audit.py
$PY scripts/build_v22_fp_evidence.py --check   # offline; a rebuild needs --pool <scratch>
$PY scripts/check_v22_fp_verdicts.py
# review instrument (D082): evidence readiness, practice set, program walk; all offline, no verdict
$PY scripts/fp_review.py readiness
$PY scripts/build_v22_fp_rehearsal.py --check
$PY scripts/fp_review.py rehearse --auto --set sample > /dev/null
$PY scripts/fp_review.py rehearse --auto --set rehearsal > /dev/null
# how blind the blind sheet is (D092): a program guesses origin and arm from the sheet's columns
$PY scripts/fp_blinding_audit.py
$PY scripts/fp_blind_view.py
$PY scripts/fp_blind_view_audit.py
$PY scripts/build_v22_paper.py
# post hoc robustness: world-level deltas, jackknife, interval methods, price sensitivity (D062)
$PY scripts/build_v22_robustness.py
# post hoc date-tolerant floor: re-analyse its committed rows (D065; no world is read)
$PY scripts/posthoc_date_floor.py build > /dev/null
# post hoc positional guess on the delivery-cutoff class (D086; committed rows and the
# committed scan inventory only, no world is read)
$PY scripts/posthoc_positional_guess.py > /dev/null
# post hoc repricing of the substantive principal as a tax (D097; committed rows only)
$PY scripts/posthoc_tax_base.py > /dev/null
# post hoc reading of the art. 12 pieces: reductions and period (D101; committed rows only)
$PY scripts/posthoc_art12_reading.py > /dev/null
# post hoc H5 cell by defect, counts against prices, the date-format reading stress-tested
# (D126; a step here since D131). Committed rows only; it reads what build_v22_registered.py,
# build_v22_h5.py and posthoc_date_floor.py wrote above, so it runs after all three.
$PY scripts/posthoc_h5_depth.py > /dev/null
# post hoc H5 margin split into a parser term and a residual: normalisation only, class
# excluded, semantic only, on shared resamples (D144). Committed rows only; it reads what the
# step above wrote (the D126 ledger), so it runs after it.
$PY scripts/posthoc_h5_counterfactual.py > /dev/null
# D062-D065 carried into SUMMARY.md, the README block and the paper macros/tables (D072)
$PY scripts/build_v22_posthoc_digest.py
# prose macros and the two paper-side tables (reads the artifacts written above)
$PY paper/build_v22_prose.py
# then, for the PDF:  (cd paper && tectonic malha.tex && cp malha.pdf malha_v22_draft.pdf)
