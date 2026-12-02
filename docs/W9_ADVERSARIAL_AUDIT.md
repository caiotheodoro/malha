# Wave-9 adversarial audit of the wave-8 integrated head

Lane `adversarial-release-paper-audit`, branch
`hillclimb/w9/malha-adversarial-release-paper-audit`, from
`hillclimb/w8-integrated-malha` at `105bd1d23a34f2f1c70e3432e164fea6f81a737d`.
Decision entry: D144. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. No provider was called.

This is a reading of one head by one worker on a shared machine with a small
compute budget. It is not a receipt and it closes nothing. The wave-8
verifier's report is `ready` with no blocking finding; this lane had none to
close. No result figure is typed here; a count a command prints is left to
the command.

## Verdict

The wave-8 head is closed under D107 and its claims about that hold when
read again. Three things were found that no gate read, and each is corrected
by the smallest change and held by a test. Four things were looked at and
left as they are, with the reason.

## Findings corrected

| # | area | finding | correction |
|---|---|---|---|
| 1 | release order, duplicate-looking index commits | `d97299c91`, `a2a229739` and `43d207c40` are three consecutive commits of step `index` with one message and no source commit between them. They are not duplicates: `release/hf-v2.2/VERSIONS.json` of each names the commit before it as the source commit, so the second and third index an index commit. Cause, read from the three committed `UPLOAD_PLAN.json`: the first two carry one blocker, the source commit was not on the remote. `results/ci/closure_runbook.py` committed the step's paths and only then found that the step did not hold; each further call ran `make release-refresh` on the new HEAD. The third plan has no blocker; `results/ci/github_observation.json` lists a push run for `a2a229739`. The same pair is in the first walk (`055877f27`, one blocker), followed there by a source commit. The third walk pushed first and has one `index` commit, `3f8afc002`, whose source `7e1494daa` is a source commit. The closed head is not affected. Neither D142 nor the wave-8 report mentions the three commits | the runbook reads the index it just wrote and refuses before the commit when it does not hold: nothing committed, nothing reverted, HEAD and the source commit stay, and the same call succeeds once the cause is removed. `tests/test_closure_runbook.py::test_negative_control_an_index_that_does_not_hold_is_not_committed_and_the_source_stays` fails on the wave-8 runbook and passes on this one. A paragraph is added to `docs/RELEASE_ORDERING.md` |
| 2 | generated-number discipline | the v2.1 block of `README.md` and the second paragraph of the abstract carry BRL figures and an episode count typed by hand; the README's v2.2 section is held to `results/v22/SUMMARY.md`, and no test read the v2.1 figures | every one was read against `results/v2/analysis.json` and agrees with it. `tests/test_v21_typed_figures.py` now holds them, with a control. No figure changed |
| 3 | paper and package metadata | the `\date` line of `paper/malha.tex` ended with 30 November 2026, and `CITATION.cff` and `.zenodo.json` carried that date, while the text cites D101 and D126 by number, entries dated 1 and 2 December. The preflight holds that the three dates are equal to each other, not that they follow the text | the line names 2 December 2026 as the date until which post hoc sections were added; the two metadata files carry it; `tests/test_paper_date_line.py` holds that the last date of the line is not earlier than the newest decision the text cites. The owner may choose a later date or other words; the test only holds the order |

## Looked at and left

| # | area | what was read | why it is left |
|---|---|---|---|
| 4 | HF readiness | `scripts/hf_readiness.py attacks` exits non-zero on one control it prints as `vacuous`; `check` prints one `lagging` row (the offline proof's package section is about an ancestor of the index's commit with the same builders) | both are the verifier's items 1 and 2 and are stated by the integration. A control that cannot move its row is not a pass, so a non-zero exit is the cautious reading. The lagging row is cleared by `make hf-offline-proof` at the commit an upload starts from, which is heavier than this lane may run and is stale again after any source commit, this branch's included |
| 5 | skipped tests | the local receipt of the wave-8 slot skips tests that the two hosted receipts run | `scripts/skip_reconciliation.py explain` on the three receipts puts every one under `closure_object_not_fetched` (axis `clone`) and its reading of git agrees with each receipt; `--check` is ok. The archive rendering also shows, for wave 6, hosted receipts whose passed count is one below their collected count with no skip: that is the retrospective wave D134 gives no record, and the rendering does not hide it |
| 6 | negative and exploratory framing | README, `llms.txt`, the abstract, `.zenodo.json`, the D131 to D143 headings | each says v2.2 is exploratory, that the H5 margin is a date format, that no agent exceeds strong deterministic automation, and labels the post hoc entries. No sentence was found that claims an upload, a tag push, a human verdict or a confirmatory result. `scripts/release_ordering.py invariants` (which reads the claim surfaces) is ok |
| 7 | arXiv package | `paper/arxiv/MANIFEST.json` against the tree at the wave-8 head | every listed source file except the built `malha.bbl` is in the tree with the listed hash, and the committed PDF has the hash the manifest and the preflight name. This is a static reading; the verifier ran `make arxiv-check`. After finding 3 the package is stale on this branch by construction |

## Rejects

Nothing of wave 8 is rejected. Not adopted from this lane's own reading:

- Making `hf-readiness-attacks` exit 0 with a vacuous control. Rejected: it
  would turn "could not be tested" into "passed".
- Squashing or rewriting the three `index` commits. Rejected: history is the
  evidence for finding 1.
- Refreshing the offline proof, the PDFs, the arXiv manifest, the preflight,
  the release indexes or the cross-gzip receipt here. Not allowed to this
  lane and stale again after the integration's first source commit.
- A gate on the training paragraph's episode count in the README and the
  abstract. Not done: the file that would back it was not identified with
  certainty in the time this lane had, and a test against a guessed field
  would be a typed number with a test's authority. It stays ungated and is
  listed below.

## What was run

With an existing environment of the main checkout, read only, and
`PYTHONPATH=src`; no environment was created and `uv run` was not used.

At `105bd1d23`:

| check | result |
|---|---|
| `scripts/release_ordering.py status`, `check`, `invariants` | closed over `7e1494daa`; ok; ok |
| `scripts/hf_readiness.py check`, `attacks` | consistent with one lagging row; non-zero on one vacuous control, none unseen |
| `scripts/skip_reconciliation.py --check`, `explain` on the three slot receipts | ok; every skip under one declared cause |
| `results/ci/receipt_index.py --check` | ok |
| `results/ci/closure_runbook.py plan` in a scratch worktree at `d97299c91` (removed afterwards) | step `index` does not hold: the committed plan has a blocker |
| typed v2.1 figures against `results/v2/analysis.json` | all agree |
| arXiv manifest hashes against the tree | all agree |

On this branch:

| check | result |
|---|---|
| `pytest tests/test_closure_runbook.py` | passes; the new control fails with the wave-8 runbook put back |
| `pytest tests/test_v21_typed_figures.py tests/test_paper_date_line.py` | pass |
| `ruff check` on the changed and added files | ok |
| `scripts/append_only_gate.py gate` | ok; the new heading is checked |
| `scripts/provenance_consistency.py build`, then `check` | decision-range macro and tag statement regenerated; ok |
| `scripts/release_ordering.py invariants`, `scripts/skip_reconciliation.py --check` | ok |
| `scripts/release_gate.py keys`, `privacy`; `scripts/scrub_provider_ids.py --check` | ok |
| `scripts/frozen_base.py gate` | fails, as it does at every descendant of the wave-8 head until the integration advances the record (`scripts/frozen_base.py advance`, D111): the record of bases ends at wave 7. Every frozen and sealed path is identical to every listed base, and `git diff 105bd1d23` lists nothing under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md` or `PRE-REGISTRATION*.md` |

## Not done

- The full suite, a fresh-clone receipt, `make repro-v22`, `make
  writers-check`, the release and Hugging Face rebuilds, `make
  arxiv-package`, `make paper-preflight`, `make hf-offline-proof`, `make
  hf-cross-gzip`. The wave's rules for workers forbid them.
- The PDFs are not rebuilt after the date line changed, so `make
  arxiv-check`, `make paper-preflight-check` and the tests that read the
  committed manifest or preflight are expected to fail on this branch until
  the integration rebuilds them. This branch adds source commits, so every
  layer file is stale on it and `make release-order` says so.
- The runbook change is tested against stubs, as every test of that file
  is. It was not exercised in a real closing run.

## Still open, unchanged by this lane

Owner's: `prereg-v3` is not pushed (D117, D139). Nothing is on Hugging Face
(D129, D140). Nothing is on arXiv. The revenue-field choice is not made
(D136). The seed-521 design is not adopted (D121, D122). No human
false-positive verdict exists and the packet receipt with real scan images
is absent (D137).

Not the owner's: no open frontier cell advanced (D138). Wave 6 has no
closing record (D134). The wave-7 record is not on the wave-7 remote branch
(D141). The hosted run of the last wave-8 commit is green by the verifier's
reading and is not stored. The one-second tie in `window_state()` remains
(D142). Ungated typed figures remain in the README's and the abstract's
training paragraph.
