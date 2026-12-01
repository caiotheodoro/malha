# CI coverage and branch observability

What the hosted workflow runs, what was seen to run, and what is not covered.
This file carries no result number; the files under `results/ci/` do.

## What runs

`.github/workflows/repro.yml` runs on pushes to `main` and `hillclimb/**`, on
pull requests and on manual dispatch. It checks out full history, bootstraps
the locked environment with the pinned Tesseract, and calls
`scripts/ci_validate.py run --tier extended`. Each step is the command a person
would type; a failing step does not stop the later ones; the receipt, the JUnit
report and the step logs are uploaded as an artifact, and the job summary names
every failing and skipped test.

| Tier | Steps |
|---|---|
| `validate` | the four prerequisites of `make validate`, in order (`tests/test_ci_validate.py` holds the equality) |
| `repro` | plus `make frozen-gate`, `make repro-v22`, `make repro-pool` |
| `extended` | plus `make export-check`, `make realism-check`, the two missing-cells `--check` commands |
| `full` | plus `make arxiv-check` and `make paper-preflight-check` (D096) (need TeX; not asked of the hosted runner) |

`make ci-receipt` runs a tier locally and writes `results/ci/validation_receipt.json`.
`make ci-receipt-check` fails unless every committed receipt is green and is
about the contents of HEAD (a hash of the tracked tree without `results/ci/`).
`make ci-observe` records the Actions runs the GitHub API returns, with the
steps of each run at the branch head, in `results/ci/github_observation.json`.

## What was observed

- `results/ci/github_actions_receipt.json` is the receipt uploaded by the first
  run of this workflow on `hillclimb/w3/malha-full-green-ci`. It is **red**: one
  test fails, and the receipt names it. Every other step of the `repro` tier
  passed in that run. It is also stale against any later tree, and
  `make ci-receipt-check` says so.
- The failing test is `tests/test_hf_artifacts.py::test_committed_index_rebuilds_from_its_commit`.
  The step log of that run shows the rebuilt card differing from the committed
  one in the folder's byte total. `BUILDINFO.json` describes the build machine
  and clone and is counted in that total, so the committed Hugging Face index
  cannot be rebuilt byte for byte on a machine whose `BUILDINFO.json` has
  another size. This is the failure the wave-2 report could not name. It is not
  fixed on this branch: the fix belongs to the lane that owns
  `scripts/build_hf_artifacts.py`, and no test was loosened here.
- `results/ci/github_observation.json` is what the API returned when it was
  written. At that moment the run at the branch head was still in progress, so
  the file holds no verdict for the head.

## Limits

- No green run of the full suite exists for this branch, on the hosted runner or
  locally. A local full-tier run was started twice and abandoned because the
  shared machine was overloaded; no local receipt is committed.
- The `extended` steps and `arxiv-check` have not been seen to finish under
  `scripts/ci_validate.py`.
- A receipt names the commit it ran on and is committed afterwards, so the
  observation is always about an ancestor of the commit that stores it.
- The hosted runner resolves `.python-version` to the interpreter it finds; the
  receipt records which (`tools.python`). It was not the patch release used on
  the development machine.
- The lane wrote no decision entry. The integration wrote one, D080 in
  `docs/DECISIONS.md`, and rebuilt the generated decision range, the PDFs and
  the arXiv manifest with it (D087).
