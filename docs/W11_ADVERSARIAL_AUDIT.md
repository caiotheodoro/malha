# Wave-11 adversarial audit of the wave-10 integrated head and its verifier report

Lane `adversarial-w10-verifier-residual-audit`, branch
`hillclimb/w11/malha-adversarial-w10-verifier-residual-audit`, from
`hillclimb/w10-integrated-malha` at `4a2db80b694dd805957937721182a8b0f09c7719`.
Decision entry: D175. Nothing was tagged, uploaded, deposited, submitted or
opened as a pull request. No provider was called.

This is a reading of one head by one worker on a shared machine with a small
compute budget. It is not a receipt and it closes nothing. The whole suite
was not run here, no fresh-clone receipt was made, and no step of the D107
order was walked. No result figure is typed here; a count a command prints
is left to the command.

## Verdict

The verifier's blocking finding B1 is confirmed and its cause is as the
verifier bisected it. Three things about it were not in the report and are
stated below (rows 1 to 3); two are corrected by the smallest change and
held by tests with controls, one is a fact the integration needs before it
repairs the head. The wave-10 head stays recorded as a head whose suite
failed: nothing here rewrites it, and this lane's head is not closed.
Six other areas were attacked and left, with what was tried.

## B1: what was found

| # | finding | what was done |
|---|---|---|
| 1 | The rendering `results/ci/skip_profile/README.md` listed the receipts of the top-level slot. Step `commit_receipts` replaces the slot after the run its receipts record, so the file is stale at every closed head whose slot held a replayed commit's receipts before the walk. `scripts/skip_reconciliation.py` reads archived receipts only, for this reason (D147); D158 did not follow it. `docs/CI-COVERAGE.md` told the reader to re-render after the archive step and said nothing of the closing walk | `scripts/skip_profile.py` renders from the archived receipts (`rendered_receipts`); the gate still reads the slot when it holds a record against the receipts of its commit. Tests in `tests/test_skip_profile.py`: the rendering names no slot receipt; the gate answers the same with the slot empty, holding the replayed commit's receipts, and holding another commit's; the old rendering is the control that is refused. The three states were also made in the working tree by hand (slot files of `c51f9cbf8`, of HEAD, and removed) and `--check` exited 0 in each. `docs/CI-COVERAGE.md` corrected |
| 2 | The verifier's repair ("re-render the file") is one commit short of a closed head. With the file re-rendered and committed alone, `scripts/release_ordering.py status` prints CLOSED and `scripts/release_ordering.py check` fails: `results/ci/RELEASE_CLOSURE.json` holds the digests of the layer files and the list of paths that differ from the source commit, and the rendering is among them. `results/ci/closure_runbook.py verify --wave w10` fails on that gate and passes the receipt, archive and closing-record gates | Not repaired here: step `release_close` rebuilds the release from the index commit and reads the public remotes, and is the integrator's. The first commit of this lane (`f9c7bba09`) is exactly the re-rendering, by the unchanged script, `results/ci/` only, so that the suite can be read at wave-10 contents with the stale file cured: see "Hosted run" below |
| 3 | No step of the order, and no closing gate, runs a test after the receipt commit. "Differs from the receipt commit only under `results/ci/`" is what every gate checks, and a test that reads `results/ci/` is outside what that sentence protects. `docs/W10_INTEGRATION_REPORT.md`, section 4, calls the receipt run "the suite at the closed head" | `scripts/final_head_tier.py` names by text the test files that can read `results/ci/` and runs only those (`make final-head-tier-plan`, `make final-head-tier`); it refuses when a path outside the directory differs from the receipt commit. `tests/test_final_head_tier.py` holds the selection on a generated tree, holds that `tests/test_skip_profile.py` is selected here, and holds the refusals in a scratch repository. It is not wired into the order (the step list is what receipts and ledgers are held to; that change needs a walk). The report is left as written; D175 states the correction |

Consequence for the archive, not decided here: under D157 a wave is
archived with the stored run of its pushed head, and
`results/ci/final_head_evidence.py fetch` refuses a run that is not a
success. Wave 10 cannot be archived on `4a2db80b6`. Either wave 10 gets a
later head (the re-rendering, `release_close` again, a push, a green run,
all under `results/ci/`, receipts unchanged), or the failed run is recorded
as the wave's outcome by a decision. `results/ci/closure_runbook.py`
refuses to walk wave 11 while wave 10 has a record and is not archived, so
the integration meets this before its own walk.

## Hosted run

The first commit of this lane, `f9c7bba09bcc2a0f21644e9f0ebdbb7882d76b70`,
is the wave-10 head with the one file re-rendered by the unchanged script.
GitHub ran the workflow on it: run `47029317137`, concluded `failure`, both
jobs. This is a negative result for that commit and is kept as one.

What the run shows, read from the summary each job prints: the two tests of
B1 pass, and one test fails in each job,
`tests.test_frozen_base::test_committed_record_against_this_clone`, with
the step `frozen_gate`. Every other step of both jobs is `passed`. The
failing test and the gate say the same thing, and it is not about wave 10's
contents: `results/provenance/frozen_bases.json` ends at wave 9 and this
branch descends from the wave-10 integrated head, which the gate requires
the record to name (D111). The wave-10 branch itself is not held to that
(its own head is not yet a base), so the run does not show a second defect
of the wave-10 head. It also does not show a green run of it: no run of
those exact contents on the wave-10 branch exists.

The second and later commits of this lane append the wave-10 head to the
record with `scripts/frozen_base.py advance`, as the gate's message asks
and as was done for each earlier wave. The entry is the ref, the wave and
the commit and nothing else, so another lane that runs the same command
writes the same bytes. Whether GitHub's run of this lane's last commit
succeeded is not written in this file, which is part of that commit; the
lane's report to the integration carries the run and its conclusion.

## Attacked and left

| # | area | what was tried | what it showed |
|---|---|---|---|
| 4 | other files that render the slot | every module that names a slot receipt or `slot_receipts` was read for a committed file written outside the paths of a closing step: `scripts/skip_reconciliation.py` (archived receipts only), `results/ci/receipt_index.py`, `results/ci/closing_record.py`, `results/ci/closure_fixedpoint.py` (their files are written by the closing steps themselves), `scripts/release_ordering.py` (written last) | no second file of the kind. The verifier's whole-suite run at `4a2db80b6` failed in `tests/test_skip_profile.py` only, which agrees |
| 5 | Hugging Face offline proof, vacuity | `scripts/hf_readiness.py check` and `attacks` at this head; the receipt's source commit against the index; the definition of `vacuous` in the script (a row that had the expected status before the mutation) | consistent, no lagging row; every attack refused and every control accepted from a state that read otherwise. The proof is of the commit the index names, which is not HEAD by design (D107); it says nothing about an upload and none exists. Not rebuilt here: `make hf-offline-proof-check` builds the folder |
| 6 | H5 counterfactual framing | the README paragraph on D150 read sentence by sentence against `results/v22/posthoc_h5_counterfactual/SUMMARY.md`; `scripts/posthoc_h5_counterfactual.py --check` and `scripts/posthoc_h5_guard_sensitivity.py --check` | each sentence is what the file says, the paragraph carries no figure, and it does not soften the registered negative: the residual is stated as not resolved and the slice in the agent's favour as measured against a rule that recovers nothing. Both checks report the committed outputs as current |
| 7 | training-count gate | three edits in the working tree, each reverted: the README count changed; the spelled-out count of the paper's appendix sentence changed; the count of a dated log line of `docs/V2_STATUS.md` that states the SFT evaluation in another word order changed | the first two are refused, each naming its span. The third passes: the restatement pattern is one phrase, and that line (a status log of November, about the SFT arm) is neither a span nor matched. Left: the file is a dated log with other figures of its day, D160 states that spans are found by typed anchors, and registering log lines would hold history to today's artifact. A reader should not take a count from `docs/V2_STATUS.md` |
| 8 | owner-open items | D165 "Not done", section 5 of the report, the verifier's note 5 | they agree; no file claims a tag pushed, an upload, a submission, a human false-positive verdict, a revenue-field choice or an adoption of seed 521. This lane decides none of them |
| 9 | release history | remote tags; the frozen paths; the decision log | the remote holds `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts` and no other tag. D163 is dated after D164 and D165, which the append-only gate prints as a note and D165 states; D175 is dated after all three. The frozen paths have no difference from the wave-10 head; the tag audit, the provenance gate with its prereg-v3 checks, the append-only gate and the privacy gate pass at this head, and the frozen gate passes once the wave-10 head is in the record (see "Hosted run") |
| 10 | generated-number discipline | `scripts/provenance_consistency.py check` before and after D175; the new files of this lane | the decision-range macro and the tag statement were rebuilt for D175 (`scripts/provenance_consistency.py build`); the PDFs and the arXiv manifest were not, and are the integration's, as in wave 10. No file of this lane types a result figure |

## Not run

The whole suite, `make validate`, a fresh-clone receipt, `make writers-check`,
`repro-v22`, `repro-pool`, the release and Hugging Face rebuilds, step
`release_close`, `make final-head-tier` as a whole, any provider call.
Run: `tests/test_skip_profile.py` and `tests/test_final_head_tier.py`, each
alone, and the read-only checks named in the rows above.

## Rejects

- Wiring the tier into `results/ci/closure_runbook.py` as a step. Rejected
  here: the step list is what the wave's receipts, ledger and closing record
  are held to, and a change to it is proved only by a walk.
- Re-rendering inside step `commit_receipts`. Rejected: the file would
  still depend on the slot, and a later commit under `results/ci/` (the
  stored run of D157, an archive) would move it again.
- Storing the failed run of `4a2db80b6` as final-head evidence. Rejected
  here: `fetch` refuses it by rule, and relaxing that rule is a decision
  about a gate, not a correction.
- Registering the log lines of `docs/V2_STATUS.md` as spans of the
  training-count gate (row 7).
