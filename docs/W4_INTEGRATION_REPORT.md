# Wave-4 integration report — malha

Branch `hillclimb/w4-integrated-malha`, from `hillclimb/w3-integrated-malha`
(`556a5f23`). Decision entry: `docs/DECISIONS.md` D098. Nothing was tagged,
uploaded, deposited, submitted to arXiv or opened as a pull request.

This file is part of the tree the receipts are about, so it cannot quote
them. What ran at the closed head, with its outcome, is in
`results/ci/W4_CLOSING.md` and the receipts next to it; `make
ci-receipt-check-all` says whether they describe the commit you are reading.

One deviation from the instructions: the bare repository named in them
(`w4-shared-work/malha.git`) does not exist on the machine. The clone was
made `--shared` from `w3-shared-work/malha.git`, as every wave-4 worker did,
and every branch was fetched from GitHub.

## Checkpoints

Ten lanes were evaluated (diff against the base, evidence committed, wording,
frozen paths, gate changes). Ten were merged; none was rejected. Every lane
leaves `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`,
`PRE-REGISTRATION*.md` and the sealed inputs untouched (`make frozen-gate
BASE=origin/hillclimb/w3-integrated-malha` at the integrated head), and every
lane only appends to `docs/DECISIONS.md`.

| Entry | Lane | Head | What it adds | What it does not show |
|---|---|---|---|---|
| D088 | `overlay-agent-harness` | `16a409a0` | A second episode on the D078 overlay pairs; the protocol was committed before the rows. | Anything beyond one more episode: episode 1 exists for every eligible pair (`results/v3_overlay/replicate/REPORT.md`), on one cell, one model family and one noise level, and it is not evidence about a registered hypothesis. Provider rows cannot be rerun without credentials. (This cell said "a partial replicate"; corrected after the wave-4 verifier's report, see the entry in `docs/DECISIONS.md` that corrects the D097 and D088 wording.) |
| D089 | `hf-determinism-fix` | `5013044a` | The Hugging Face folder built with several gzip implementations; what moves is recorded and checked. | One machine. A different gzip still fails the D079 byte gate, by design. |
| D090 | `full-green-ci` | `2cab9afa` | A hosted job with TeX, one receipt per hosted job, the preflight in the full tier, a closing procedure. | The lane's receipts were about the lane's tree. |
| D091 | `missing-cells-depth` | `826d9412` | Three open cells advanced post hoc; the guard gains checks. | No cell was completed. Lowest value of the ten; merged because it is honest about that and tightens the guard. |
| D092 | `fp-audit-instrument` | `3fd85523` | A live-image receipt, a packet check and a blinding audit of the review sheet. | No human verdict exists. The audit finds the sheet is not blind to origin and says so. |
| D093 | `preregv3-provenance` | `f97055a8` | The recorded `prereg-v3` objects committed and verified; the hosting service's ref log as an upper bound. | The bound orders nothing before measurement. The tag is still absent from the remote. |
| D094 | `seed521-v3-design` | `77617fab` | Every class's injector targets swept against the frozen gate. | A design. Nothing in `src/` adopts it. |
| D095 | `hf-release-execute` | `ebbd6978` | One publish command on the D079 gate, an index freshness check. | No upload was executed: no credentials. |
| D096 | `paper-final-read` | `112850ce` | The preflight report regenerated and its static rows gated without TeX; the macro check covers every macro file. | Compilation on arXiv's TeX. |
| D097 | `adversarial-v22` | `74084846` | The substantive term repriced under statutory readings, post hoc. | The result is unfavourable to the registered H1 and H5 readings under those readings; the registered results stand as registered and the paper prints both. |

The statutory rates typed in `scripts/posthoc_tax_base.py` (D097) were read
against the statutes the script cites and are the statutory ones.

## Decision numbers

Nine lanes numbered their entry D088; `full-green-ci` wrote none. By the D067
rule they are numbered in merge order, D088 to D097 as in the table. The
overlay lane keeps D088 because its protocol file, committed before its
rows, carries the number. For each other lane the number was changed in the
files that lane added or changed, in one commit on top of the lane head
before the merge. Three generated records carry the number as a label
(`results/v22/fp_audit/blinding/BLINDING_AUDIT.json`,
`results/v22/fp_audit/instrument/LIVE_IMAGE_CHECK.json`,
`results/v3_design/coverage_sweep.json`); their generators reproduce them
with the new label (`make fp-blinding`, `make fp-readiness`, `make
coverage-design-check`). D090 was written by the integration from the lane's
own description in `docs/CI-COVERAGE.md`. D098 is the integration entry.

## Edits made by the integration

- `docs/DECISIONS.md`: D090 and D098.
- `scripts/paper_preflight.py`: the list of generated-macro prefixes gains
  the one D097 introduces. Without it the D096 check fails on the merged
  tree, correctly: it refuses a macro file it does not search.
- `scripts/paper_preflight.py`, `scripts/ci_validate.py`,
  `tests/test_paper_preflight.py`: D090 and D096 fixed the same wave-3
  finding twice. Kept: one `paper_preflight_check` step, D090's three-count
  summary, D096's macro check, D096's static-row test.
- `docs/CI-COVERAGE.md`: the last sentence points to D090.
- `Makefile`: the targets of eight lanes combined. `validate` is unchanged.
- Regenerated on the integrated tree, not taken from a lane: the decision
  range and tag statement, the prereg-v3 proof files, both PDFs (pdfLaTeX,
  BibTeX), `paper/arxiv/MANIFEST.json`, the paper preflight, the cross-gzip
  receipt and note, `release/v22-exploratory/` and `release/hf-v2.2/` with
  the plan against the public remotes.
- `scripts/rebuild_v22.sh` on the merged tree changed no tracked file.

No gate was relaxed. No number was typed by the integration.

## Validation

Before the generated files were rebuilt, `make validate` on the merged tree
failed in exactly the tests that compare those files with the tree (the two
preflight tests and the cross-gzip receipt test) and passed everything else.
They were then rebuilt. The lane checks that no tier runs were run by hand at
the integrated tree and passed: `make overlay-check`, `make
overlay-replicate-check`, `make seed521-design-check`, `make
coverage-design-check`, `make fp-readiness`, `make fp-blinding`,
`scripts/posthoc_tax_base.py --check`, `scripts/prereg_v3_proof.py verify`,
`make hf-cross-gzip-check`, `make frozen-gate` against the wave-3 head.
`make overlay-check` needs the ignored directory `results/generated/` to
exist; on a fresh clone it fails until that directory is made. That is the
base's behaviour and was left alone.

The closing run is the `full` tier of `scripts/ci_validate.py` with the
frozen base set to the wave-3 head, then the two hosted jobs. Outcomes:
`results/ci/W4_CLOSING.md`.

## Wave-3 verifier residuals

1. Stale, ungated paper preflight: closed. Regenerated; gated without TeX in
   `make validate` and with TeX in the full tier (D090, D096).
2. `make ci-receipt-check` failed on a stale red receipt: the procedure to
   close it is D090's. Whether it was completed here: `results/ci/W4_CLOSING.md`.
3. `docs/CI-COVERAGE.md` out of date: rewritten (D090).
4. "Every check holds" wording: the summary now prints passes, failures and
   observations separately (D090).
5. No hosted TeX build: a second hosted job runs the full tier (D090). The
   hosted frozen gate still compares with the default snapshot, not the
   previous integrated head; the local closing run uses the wave-3 head.
6. Open by design, still open: no human verdict in the false-positive audit;
   no unmeasured cell completed; `prereg-v3` absent from the remote and not
   dated by a clock that orders it before measurement; the seed-521 design
   not adopted; the Hugging Face upload never executed. Cross-gzip equality
   is no longer unmeasured (D089), on one machine.
7. Provider rows cannot be reproduced without credentials: unchanged, and
   D088 and D091 add more such rows.

## Limits that stay visible

- `make hf-fresh` reports the indexes stale at the closed head, by the
  cross-gzip receipt and the paths under `results/ci/`. D098 says why both
  cannot be current at one commit. `make hf-publish` needs `--allow-stale`
  at this head.
- `dirty()` in `scripts/ci_validate.py` can misread the first line of `git
  status --porcelain`; it errs toward a red receipt (D090).
- `scripts/package_arxiv.py` writes under one fixed path in `/tmp`; two
  runs at once on one machine collide.
- The hosted TeX job reproduces the arXiv manifest only while the runner's
  TeX packages match the ones that wrote it.
