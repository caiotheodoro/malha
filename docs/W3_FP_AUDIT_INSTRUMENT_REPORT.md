# Wave-3 lane `fp-audit-instrument`: what was run and what was not (D082)

No verdict was entered and no reviewer has used the tool. Counts are in the
generated files named below, not here.

## Ran to completion on this branch

- `scripts/fp_review.py readiness` and `readiness --check`: ready, no gap
  (`results/v22/fp_audit/instrument/READINESS.md`).
- `scripts/fp_review.py rehearse --auto --set sample` and `--set rehearsal`:
  every item rendered with its checklist, no problem reported.
- `scripts/build_v22_fp_rehearsal.py --pool <scratch>` (build) and
  `--pool <scratch> --check` (second regeneration compared with the committed
  practice set): ok, Tesseract version in
  `results/v22/fp_audit/rehearsal/REHEARSAL_MANIFEST.json`.
- `tests/test_v22_fp_instrument.py`, `tests/test_v22_fp_evidence.py`,
  `tests/test_v22_fp_audit.py`, `tests/test_arxiv_package.py`,
  `tests/test_v22_posthoc_digest.py`, `tests/test_provenance_consistency.py`:
  no failure printed. The instrument tests were last run before two small
  later edits (two lint fixes in the test file, the "Written by" line of the
  practice sheets) and were not rerun after them.
- `uv run ruff check src tests scripts`, `make privacy-gate`,
  `scripts/release_gate.py frozen --sealed` against the wave-2 integration
  branch, `scripts/provenance_consistency.py check`,
  `scripts/verify_arxiv_package.py` (pdfLaTeX and tectonic): ok.

## Did not complete

- **The full test suite was not run to completion** after the change, and
  neither was a baseline run before it. The shared machine was overloaded and
  both runs were stopped. `make validate` is therefore not shown to pass on
  this branch.
- **The live image check is partial.** `readiness --pool` needs all the
  sample's worlds regenerated; the regeneration was stopped with the
  `noisy_scan` worlds incomplete. On the worlds present when it was stopped,
  no image differed from the hash in the evidence; the rest were missing or
  still being written, and the command reported FAIL for that reason. It has
  to be rerun on a complete pool before a reviewer starts:
  `uv run python scripts/build_v22_fp_evidence.py --pool <scratch> --check`
  then `uv run python scripts/fp_review.py readiness --check --pool <scratch>`.
- `scripts/rebuild_v22.sh` was not run end to end; the lines this lane added
  to it were run one by one.

## Side effects of adding a decision entry

`paper/tables/provenance_macros.tex` and
`results/provenance/tag_statement.json` were regenerated for the new last
decision; the two PDFs were rebuilt with pdfLaTeX (one line of text differs:
the decision range) and `paper/arxiv/MANIFEST.json` was regenerated. Nothing
was submitted anywhere. Another lane that adds a decision entry will conflict
on these generated files; regenerate them after merging rather than picking a
side.
