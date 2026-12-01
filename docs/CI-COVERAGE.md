# CI coverage and branch observability

What the hosted workflow runs, what was seen to run, and what is not covered.
This file carries no result number; the files under `results/ci/` do.

## What runs

`.github/workflows/repro.yml` runs on pushes to `main` and `hillclimb/**`, on
pull requests and on manual dispatch. It has two jobs on two machines. Each
checks out full history, bootstraps the locked environment with the pinned
Tesseract, and calls `scripts/ci_validate.py run`. Each step is the command a
person would type; a failing step does not stop the later ones; the receipt,
the JUnit report and the step logs are uploaded as an artifact, and the job
summary names every failing and skipped test.

| Job | Runner | Tier | Committed copy of its receipt |
|---|---|---|---|
| `fresh-clone` | `ubuntu-24.04`, no TeX | `extended` | `results/ci/github_actions_receipt.json` |
| `fresh-clone-tex` | `ubuntu-22.04`, TeX Live and poppler from the distribution | `full` | `results/ci/github_actions_full_receipt.json` |

| Tier | Steps |
|---|---|
| `validate` | the four prerequisites of `make validate`, in order (`tests/test_ci_validate.py` holds the equality) |
| `repro` | plus `make frozen-gate`, `make repro-v22`, `make repro-pool` |
| `extended` | plus `make export-check`, `make realism-check`, the two missing-cells `--check` commands |
| `full` | plus `make arxiv-check` and `make paper-preflight-check` (both compile the paper) |

Why the second job is on another Ubuntu release: the arXiv package hash depends
on the installed `plainnat.bst` (D075), and the preflight report (D085) names
the pdfTeX and poppler builds that produced it. The committed manifest and
report were written with the TeX Live and poppler packages of Ubuntu 22.04, so
the job installs those packages on that release. A runner with another TeX
fails the two steps; it does not skip them. The two jobs also differ in the
Python build `uv` resolves, which is how the wave-2 rebuild failure was found.

`make ci-receipt` runs a tier locally and writes `results/ci/validation_receipt.json`.
`make ci-observe` records the Actions runs the GitHub API returns, with the
jobs and steps of each run at the branch head, in `results/ci/github_observation.json`.
`make ci-fetch` does the same, stores the receipt each job uploaded byte for
byte, and fails unless the head is green and both receipts were stored.
`make ci-receipt-check` fails unless every committed receipt is green and is
about the contents of HEAD (a hash of the tracked tree without `results/ci/`).
`make ci-receipt-check-all` also fails when one of the three receipts is absent.

## Closing a branch head

A receipt names the commit it ran on and can only be committed afterwards. The
content hash leaves `results/ci/` out, so a commit that changes nothing else
keeps the receipts current:

1. Commit and push everything except `results/ci/`. Call that commit C.
2. `make ci-receipt` at C, on a machine with TeX.
3. Wait for both jobs of the workflow at C, then `make ci-fetch`.
4. Commit `results/ci/` alone and push. `make ci-receipt-check-all` passes at
   that commit and at no later one that changes another file.

The workflow runs again on the commit of step 4. Its job summary prints the
output of `ci_validate.py check` against the committed receipts, so the Actions
page of a closed head shows them as current. That print is informational: at
C itself the committed receipts are necessarily about an older tree, so the
workflow cannot require them.

## What the wave-3 verifier found, and what changed

The verifier's report on `hillclimb/w3-integrated-malha` listed these as not
blocking. Each is taken up here.

- `make paper-preflight-check` failed at the wave-3 head: the committed report
  listed paper files as changed since the release indexes' commit, from before
  the indexes were rebuilt. No tier ran the check and no test compared the row.
  The report is regenerated. `make paper-preflight-check` is now a step of the
  `full` tier, and `tests/test_paper_preflight.py` compares every static row of
  the committed report with the tree, without TeX, so `make validate` and both
  hosted jobs catch a stale row. The new test failed on the old report before
  it was regenerated.
- `make ci-receipt-check` failed at the wave-3 head: the only committed receipt
  was the red one of an earlier lane commit. The hosted run at the wave-3 head
  was green (re-read through the API from this branch; that receipt is about
  the wave-3 tree and is not committed here). The receipts under `results/ci/`
  on this branch are replaced by the procedure above; `make ci-receipt-check-all`
  says whether that holds at the commit you are reading.
- The integration report's statement that every preflight check holds was the
  script's own wording for a report made of passes and observations with no
  failure. The script now prints the three counts separately.
- `arxiv-check` was verified only locally. The second job now runs it.
- The hosted frozen gate compares with `origin/v22-exploratory-snapshot`, the
  default. `make frozen-gate` fails on any frozen or sealed path whose content
  at HEAD differs from the base, including a path the base lacks, so a pass
  against the older snapshot says those files are what they were there. It does
  not look at commits in between. A gate against the previous integrated head
  is `make frozen-gate BASE=<ref>` or `ci_validate.py run --frozen-base <ref>`;
  the receipt records which base was used.

## Limits

- A receipt is about a tree, not a commit: `check` accepts a receipt written at
  an ancestor whose files outside `results/ci/` are identical, and nothing else.
- `results/ci/github_observation.json` is what the API returned when it was
  written. Runs started later are not in it.
- The hosted TeX job reproduces the package hash and the preflight report only
  while Ubuntu 22.04 runners exist and the distribution's TeX packages stay at
  the versions the receipt's job log lists. When either changes the job goes
  red and the manifest and report have to be rebuilt on the new TeX, by a
  decision entry.
- Neither hosted job has `tectonic`; `make arxiv-check` uses it when present,
  so the tectonic page-count comparison is local only.
- `make repro-pool` is a sample of the pool. `make repro-pool-full`, the
  overlay, false-positive and seed-521 `--check` targets, and every
  provider-backed arm are in no tier.
- The hosted runners resolve `.python-version` to the interpreter they find;
  each receipt records which (`tools.python`).
- No decision entry was written on this branch, so the decision range printed
  in the paper, the PDFs and the arXiv manifest are untouched. D080 is the
  entry for the receipt mechanism. The integration should add one for the
  second job, the `full` tier's new step and the per-job receipts; its reversal
  clause is to delete the `fresh-clone-tex` job, the `paper_preflight_check`
  step, `ACTIONS_RECEIPTS`, the two Makefile targets and the new test in
  `tests/test_paper_preflight.py`.
