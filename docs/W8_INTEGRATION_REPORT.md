# Wave-8 integration report

Branch `hillclimb/w8-integrated-malha`, from `hillclimb/w7-integrated-malha`
at `89d2064ef14a4e49a0b0cb8aba317fd4a4b9fe0a`. Decision entries: D141, D142, D143.

This file is committed in step 0 of the D107 order
(`docs/RELEASE_ORDERING.md`), so it cannot state the outcome of the steps
after it. Whether the wave-8 head is closed is what `make release-order`,
`make release-closure-check` and `make closure-verify CLOSURE_WAVE=w8` print
at the head you read. The presence of `results/ci/W8_CLOSING.md` or
`results/ci/RELEASE_CLOSURE.md` shows nothing by itself (D135): the checks
are the test.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

## 1. Lanes

Ten lanes were offered. Ten were merged. None was rejected.

| merge order | lane | entry | what it adds | generated files checked on the merged tree by |
|---|---|---|---|---|
| 1 | `h5-depth-rebuild-integration` | D131 | `scripts/posthoc_h5_depth.py` is a step of `scripts/rebuild_v22.sh`; writers report rerun for the new step list | `make h5-depth-chain-check` |
| 2 | `release-order-rejected-audit` | D132 | the rejected wave-7 lane read again and rejected again on computed grounds; the closing record computes what it says of the pushed head | `tests/test_rejected_lane_audit.py`, `tests/test_closing_record_pushed_head.py` |
| 3 | `d107-closure-automation` | D133 | `results/ci/closure_runbook.py`: the D107 order as one resumable command with refusals | `tests/test_closure_runbook.py` |
| 4 | `wave6-closing-record-backfill` | D134 | wave 6 gets no record; what history and the hosted run show is indexed as retrospective | `make ci-archive-check` |
| 5 | `adversarial-integration-audit` | D135 | append-only gate for the decision log, the run journal and the list of frozen bases; two sentences of the wave-7 report withdrawn | `make append-only-gate` |
| 6 | `revenue-field-owner-decision` | D136 | the revenue-field choice as a generated owner package with draft patches; neither applied | `make revenue-field-owner-check` |
| 7 | `fp-blind-review-completion` | D137 | the machine dry run of the false-positive review completed, with a gate | `make fp-machine-dry-run-verify` |
| 8 | `frontier-quota-controller-hardening` | D138 | the guard refuses a real run inside a window the provider said is closed; no cell advanced | `make missing-cells-controller-check` |
| 9 | `preregv3-owner-execution-pack` | D139 | execution pack for the owner's push of the unpushed `prereg-v3` tag; pushes nothing | `make prereg-v3-execution-check` |
| 10 | `hf-upload-operator-runbook` | D140 | `scripts/hf_readiness.py` reads the four records of the Hugging Face folder together; uploads nothing | `make hf-readiness`, `make hf-readiness-attacks` |

Every lane appended its entry as D131. They were renumbered in merge order
on preparation commits (D067 rule); lane 1 is unchanged.

Each lane was read for: a diff under a frozen path (none: `git diff
--name-only 89d2064e HEAD` lists nothing under `src/`, `taxonomy.json`,
`CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`), deletions in
`docs/DECISIONS.md` (none; `make append-only-gate`), and its own check
target on the merged tree (last column).

## 2. Integration changes that are no lane's

- **Wave-7 closing run merged.** Steps 4 and 5 of D107 for the pushed
  wave-7 head were run after the push, on commits under `results/ci/` only
  (`d413723d0`, `7661d05bf`, `f0e2c3cb0`), and merged here. The receipts are
  about the contents of `89d2064e`. `hillclimb/w7-integrated-malha` on the
  remote was not moved (D141 says why), so the record of wave 7 is in this
  branch's history and not in that branch.
- **Wave 7 archived.** `results/ci/w7/`, `ARCHIVE` of
  `results/ci/receipt_index.py`, the pin in `results/ci/closing_record.py`.
  `results/ci/closing_record.py --check --wave w7` re-renders the record
  byte for byte.
- **Open wave is wave 8.** Its `PUSHED_HEAD` entry is the commit pushed
  after step 3 and is added by a commit under `results/ci/` only; until
  then one test of D132 fails by design (D141).
- **Tests adapted, none loosened**: see D141.
- **One closing run that was not green, and what followed (D142).** The
  first fresh-clone run of the full tier at the wave-8 contents failed one
  test, `tests/test_v22_missing_cells_e2e.py::test_wait_bound_makes_the_wrapper_send_no_request_inside_a_stated_closed_window`:
  three wrapper runs fell in one second of the journal. No receipt of that
  run was committed. The test now waits out the second, with no assertion
  changed, and the D107 order was restarted from step 1. The commits of the
  first walk (steps 1 to 3 and a pushed-head entry) stay in history; the
  pushed-head entry was replaced by the commit pushed after the second
  step 3.
- **A second closing run that was not green (D143).** After D142 the
  fresh-clone run on this machine was green and both hosted jobs were not:
  thirteen tests of `tests/test_closure_runbook.py` commit in a scratch
  repository with the identity git finds, and the hosted runner has none.
  No receipt of that walk was committed. The fixture now sets one in the
  scratch repository, with no assertion changed, and the order was
  restarted from step 1 again. The lane of D133 had no hosted run of its
  own; its merge rested on local evidence.
- **Privacy gate.** One test literal read as a mailbox; built from two
  strings. Gate unchanged.
- **Frozen-base record advanced** to the wave-7 head as pushed.
- **Conflicts.** `docs/DECISIONS.md` (entries appended in merge order).
  For the decision-range macro, the tag statement, the skip reconciliation
  and `results/ci/closing_record.py` no lane's copy was taken; each was
  rebuilt or merged on the integrated tree.
- **Rebuilt once here, taken from no lane:** decision-range macro and tag
  statement (`scripts/provenance_consistency.py build`), both PDFs, the
  arXiv manifest (`make arxiv-package`), the offline proof
  (`make hf-offline-proof`), then in the D107 order the release indexes, the
  paper preflight and the cross-gzip receipt.

## 3. Wave-7 verifier report

`needs-fix`, one blocking finding.

| finding | where it went |
|---|---|
| blocking: head `89d2064e` not closed under D107; no receipt; `results/ci/W7_CLOSING.md` absent; §4 row 2 of the wave-7 report overclaims | closing run made afterwards and merged (§2); the record states it was written after the push; the sentence withdrawn by D135. `results/ci/closing_record.py --check --wave w7` and `make ci-archive-check` are the tests |
| non-blocking: contract and runner name different revenue fields | D136: put to the owner, neither edited |
| non-blocking: `scripts/posthoc_h5_depth.py` not a rebuild step | D131 |
| non-blocking: integration report not on the remote | this file is tracked |

## 4. Validation

Before step 0, on the tree of the commit that adds this file: `make lint`,
`make privacy-gate`, `make provenance-gate`, `make frozen-gate` (with the
append-only gate), the check targets of §1, and the test suite once on the
merged tree before the rebuilds. The tests that failed in that run read a
file that a rebuild or the archiving rewrites (arXiv manifest, paper
preflight, offline proof, the open-wave set of the closing record) or read
a local branch ref of the integration clone; each was rerun after its cause
was removed. The suite at the closed head is step 4 of D107, and its result
is in the receipts, not here.

## 5. Not done

- `prereg-v3` is not pushed. Nothing is uploaded to Hugging Face. Nothing
  was deposited or submitted. No pull request was opened.
- No episode was run, no provider was called, no open frontier cell
  advanced.
- No human false-positive verdict exists; the packet receipt with real scan
  images is not written.
- The revenue-field choice is not made.
- `make writers-audit` and `make repro-v22` were not run by the integration
  outside the fresh-clone receipt of step 4, whose full tier runs the
  rebuild.
- `hillclimb/w7-integrated-malha` on the remote still does not contain its
  own closing record.
- `make hf-readiness-attacks` exits non-zero on the merged tree: one of its
  controls cannot move its row while the offline proof is an ancestor with
  the same builders (the target prints it as `vacuous`), and no attack is
  unseen. The target is in no gate; it was left as the lane wrote it.
