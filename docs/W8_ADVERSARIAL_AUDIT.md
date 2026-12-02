# Wave-8 adversarial audit of the wave-7 integrated head

Lane `adversarial-integration-audit`, branch
`hillclimb/w8/malha-adversarial-integration-audit`, from
`hillclimb/w7-integrated-malha` at `89d2064ef14a4e49a0b0cb8aba317fd4a4b9fe0a`.
Decision entry: D131. Nothing was tagged, uploaded, deposited or opened as a
pull request.

This is a reading of one head by one worker with a small compute budget. It
is not a receipt and it does not close the head. No figure of a result is
typed here; counts that a command prints are left to the command.

## Verdict

The wave-7 lanes stand. The head is **not closed under D107**, as the wave-7
verifier found, and this lane does not close it. One gap in enforcement was
found and closed by a gate. Two sentences of the wave-7 report are corrected.

## Findings

| # | finding | severity | what was done |
|---|---|---|---|
| 1 | The head is open under D107: the three CI receipts are the wave-5 ones, `results/ci/W7_CLOSING.md` does not exist | blocking (the verifier's item) | not closed here; see "Not done" |
| 2 | `docs/DECISIONS.md` is called append-only and no command failed on an edited earlier entry. The same for the run journal and the list of frozen bases | gap in enforcement; the property itself holds at this head | `scripts/append_only_gate.py`, run by `make frozen-gate` and `make append-only-gate`; `tests/test_append_only_gate.py` |
| 3 | The wave-7 report says an absent `results/ci/RELEASE_CLOSURE.md` means "not closed". The file is present and reads `closed`; it is the wave-5 record | misleading sentence | withdrawn by D131; a section is appended to the report, no line changed |
| 4 | The wave-7 report §4 row 2 says the D107 order was walked at the head. Steps 4 and 5 were not | overstated sentence | the same |
| 5 | D125 is dated one day before D124 above it; the commit that first carries it is dated the later day | clerical | not edited; the gate prints it as a note and does not fail on it; D131 gives the date to read |
| 6 | In the early part of the decision log two numbers head two sections each, and the first entries are not headings | pre-existing, below every listed base | left as it is; the gate fixes those bytes and applies its form rules only after the previous integrated head |
| 7 | D128 is tooling tested against stubs; no open cell was advanced | weak, and its entry says so | kept; no claim rests on it |

Nothing was found in a frozen path, in a sealed input, in a test that was
loosened, or in a number without a generated file behind it.

## What was run at `89d2064e`

Run with an existing environment of a sibling lane (read only) and
`PYTHONPATH=src`, not with `uv run`; no environment was created.

| check | result |
|---|---|
| `scripts/release_ordering.py status` and `check` | `OPEN`, exit 1: index, preflight and cross-gzip hold; the CI layer does not |
| `scripts/release_ordering.py invariants` | ok |
| `scripts/ci_validate.py check --require-all` | exit 1: each of the three receipts is for a tree with other contents |
| `scripts/frozen_base.py gate` | ok against every listed base |
| `scripts/skip_reconciliation.py --check` | ok |
| `results/ci/receipt_index.py --check` | ok |
| `scripts/provenance_consistency.py check` | ok |
| `scripts/fresh_clone_receipt.py check` | ok (the receipt is the wave-5 one) |
| `scripts/posthoc_revenue_base.py --check`, `posthoc_revenue_field.py --check`, `posthoc_h5_depth.py --check` | committed outputs current |
| `scripts/v22_missing_cells.py plan --check` | current |
| lane heads | the eight accepted heads and `45af5aff` are ancestors of the head; `078fc37e` and `e5a633fc` are not |
| authorship of the commits after the wave-6 head | one repo-local author; no attribution line in a message |
| decision log against each listed base | the log at the head begins with the log at each base, byte for byte |

Tampering, each reverted afterwards: a digit changed in
`paper/tables/v22_revenue_base_macros.tex`, in
`results/v22/posthoc_revenue_base/SUMMARY.md`, in
`results/v22_revenue_field/SUMMARY.md` and in
`results/v22_revenue_field/revenue_field.json` each made the lane's
`--check` report the file stale. A row deleted from
`results/v22/missing_cells/run_journal.jsonl` made `plan --check` report the
plan stale and nothing more; that is finding 2.

D126's headline (more semantic defects gained than date-format defects,
less exposure) was read against `count_vs_price.semantic_to_date_ratio` and
`count_vs_price.net_defects` of
`results/v22/posthoc_h5_depth/h5_depth.json` and agrees with them.

## What was run on this branch

| check | result |
|---|---|
| `scripts/append_only_gate.py gate` | ok; one note, the date of D125 |
| the same after one character added to a line of D110, and after one journal row deleted (both reverted) | exit 1 each time, naming the file and the line |
| `pytest tests/test_append_only_gate.py tests/test_release_ordering.py tests/test_skip_reconciliation.py tests/test_provenance_consistency.py tests/test_ci_validate.py` | all pass |
| `pytest tests/test_frozen_base.py` | one failure, `test_committed_record_against_this_clone`, and `scripts/frozen_base.py gate` fails with it: the record of bases ends at wave 6 and this clone holds the wave-7 head as an ancestor. It is the gate working as D111 wrote it, at every descendant of the wave-7 head; the integration advances the record (`scripts/frozen_base.py advance`), as it did in wave 7. No frozen or sealed path differs from any listed base |
| both gates with the record advanced to the wave-7 head in memory and in a scratch copy of the file (restored afterwards) | both exit 0; the append-only gate then compares with one more base and checks the one new heading |
| `ruff check src tests scripts` | ok |
| `scripts/release_gate.py keys`, `privacy`; `scripts/scrub_provider_ids.py --check` | ok |
| `scripts/skip_reconciliation.py --check` | ok; the new test file adds no skip site |
| `scripts/provenance_consistency.py build`, then `check` | decision-range macro and tag statement regenerated; ok |

## Not done

- The full test suite, a fresh-clone receipt, `make repro-v22`, the pool
  check, the release and Hugging Face rebuilds, the three seed-521 rebuild
  checks, `make arxiv-package`, `make paper-preflight` and
  `make hf-cross-gzip`. The wave's rules for workers forbid them; the
  wave-7 verifier ran the suite and the rebuild checks at `89d2064e`.
- The blocking item. Closing needs, at the head that carries every wave-8
  source commit and in this order: the layer files of steps 1 to 3 rebuilt,
  `make fresh-receipt CI_TIER=full`, the hosted run green and `make
  ci-fetch`, `results/ci/closing_record.py --wave` for the wave being
  closed, `make release-close`, a commit under `results/ci/` only, then
  `make release-closure-check`. This branch adds source commits, so every
  layer file is stale on it by construction (`make release-order` says so).
- The PDFs and the arXiv manifest are not rebuilt after D131; `make
  arxiv-check` and `make paper-preflight-check` are expected to fail on this
  branch until the integration rebuilds them.
- No provider was called. Nothing was read from Hugging Face.

## Still open, unchanged by this lane

`prereg-v3` is not pushed (D117). Nothing is on Hugging Face (D129). No
human false-positive verdict exists. The frontier cells are incomplete
(D128). The seed-521 design is not adopted (D121, D122). `CONTRACTS.md` and
the registered runner name different revenue fields (D124, D125).
