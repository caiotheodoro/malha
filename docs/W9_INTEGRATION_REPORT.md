# Wave-9 integration report

Branch `hillclimb/w9-integrated-malha`, from `hillclimb/w8-integrated-malha`
at `105bd1d23a34f2f1c70e3432e164fea6f81a737d`. Decision entry: D154.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-9 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W9_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w9.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w9` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

The presence of `results/ci/W9_CLOSING.md`, `results/ci/W9_CLOSING_OUTCOME.md`
or `results/ci/RELEASE_CLOSURE.md` shows nothing by itself (D135): the checks
are the test. Beside the one named above they are `make release-order`,
`make release-closure-check` and `make closure-verify CLOSURE_WAVE=w9`.

## 1. Lanes

Ten lanes were offered. Ten were merged. None was rejected.

| merge order | lane | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|
| 1 | `fp-blind-packet-completion` | D144 | both rater packets of the false-positive review built with real scan images and checked by programs; answer-sheet schema, order and redaction checks, one archive per packet; no reviewer has a packet | `make fp-packet-completion-check`, `make fp-packet-completion-verify`, `make fp-machine-dry-run-verify` |
| 2 | `observe-final-receipt-closure` | D145 | the hosted run of the pushed wave-8 head stored and reconciled with the slot receipts of the commit before it | `make ci-final-head-check` |
| 3 | `hf-proof-attack-vacuity` | D146 | the vacuous control of the stale-release attacks starts from a state its row reads otherwise; the offline proof measured again from the index's commit | `make hf-readiness-attacks`, `make hf-offline-proof-check` |
| 4 | `window-tie-skip-reconciliation` | D147 | the one-second tie of the usage-window guard kept and stated; the verdict reads every live episode; a skip no archived receipt differs in fails the archive gate | `make missing-cells-controller-check`, `make skip-reconcile-check` |
| 5 | `closure-fixedpoint-hardening` | D148 | `results/ci/closure_fixedpoint.py`: lease, ledger of walks, derived pushed-head entry, generated outcome | `tests/test_closure_fixedpoint.py`; first real use is this wave's closing run |
| 6 | `adversarial-release-paper-audit` | D149 | the wave-8 head read against its claims; the runbook no longer commits an index that does not hold; a test each for the typed v2.1 figures and the paper's date line | `tests/test_closure_runbook.py`, `tests/test_v21_typed_figures.py`, `tests/test_paper_date_line.py` |
| 7 | `h5-counterfactual-decomposition` | D150 | POST HOC, exploratory: the registered H5 margin split per world into a parser term and a residual; a governed rebuild step | `make h5-counterfactual-check`, `make h5-depth-chain-check`, `make writers-audit` |
| 8 | `revenue-field-decision-analysis` | D151 | the revenue-field choice measured on the legacy pool, every loss profile and both paths; nothing decided or applied | `make revenue-field-decision-check` |
| 9 | `seed521-adoption-rootcause` | D152 | the revenue input of the seed-521 adoption build traced; a one-line correction drafted, not applied; nothing adopted | `make seed521-lineage-check` |
| 10 | `preregv3-execution-certificate` | D153 | a push / no-push certificate for the unpushed `prereg-v3` tag; verdict `no_push` | `make prereg-v3-certificate-check`, `make provenance-gate` |

Every lane appended its entry as D144. They were renumbered in merge order
on preparation commits (D067 rule); lane 1 is unchanged.

Each lane was read for: a diff under a frozen path (none: `git diff
--name-only 105bd1d23 HEAD` lists nothing under `src/`, `taxonomy.json`,
`CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`), deletions in
`docs/DECISIONS.md` (none; `make append-only-gate`), a moved registered
figure (none: D150, D151 and D152 add post hoc artifacts of their own and
edit no committed row), and its own check target on the merged tree (last
column).

What the lanes' evidence is and is not, as each states it:

- D148 was shown by dry-run controls in scratch repositories only. Whether
  it closes a real head is what this wave's closing run shows, and the
  ledger keeps a failed attempt.
- D150 is one cell, one agent arm, read after the fact. Its residual is not
  resolved, and its semantic slice is measured against a rule that recovers
  nothing. It is not in the paper.
- D151 keeps a negative visible: a condition it wrote down beforehand is
  false on the legacy rows, and its reading rests on two replacement
  conditions. Which field the statute means is not answered.
- D144's live record of the packets is one run on one machine; the packets
  are not committed.
- D153 reads the committed records; its verdict is `no_push`.

## 2. Integration changes that are no lane's

- **Frozen-base record advanced** to the wave-8 head as pushed.
- **Wave 8 archived** under `results/ci/w8/`, with the stored hosted run of
  its pushed head (D145) copied in; `results/ci/closing_record.py --check
  --wave w8` re-renders the record byte for byte. The open wave is wave 9.
- **Tests adapted, none loosened**: the scratch-repository tests of the
  runbook and of the wrapper walk the open wave; one test of the wrapper
  restores the working directory it changes (D154).
- **Generated files that read another lane's file** rebuilt: the D124
  reader list and the three files that hash it; the writers report; the
  seed-521 lineage and the skip reconciliation after the renumbering.
- **Rebuilt once here, taken from no lane:** decision-range macro and tag
  statement, both PDFs, the arXiv manifest, then in the D107 order the
  release indexes, the paper preflight and the cross-gzip receipt.
- **Conflicts.** `docs/DECISIONS.md` (entries appended in merge order),
  `Makefile`, `docs/RELEASE_ORDERING.md`; for the decision-range macro and
  the tag statement no lane's copy was taken.

## 3. Wave-8 verifier report

`ready`, no blocking finding.

| non-blocking item | where it went |
|---|---|
| 1, 2: one vacuous attack control; one lagging offline-proof row | D146. The row reads lagging again after the index step of the closing order, as D146 states |
| 3: the wave-7 record is not on the wave-7 branch | unchanged |
| 4: the hosted run of the pushed wave-8 head not stored | D145, and the archive of wave 8 |
| 5, 6: the one-second tie; local skips against hosted ones | D147 |
| 7, 8, 9: failed walks leave no trace; two sessions in one clone; the tracked report does not state the outcome | D148, used here; the stanza above |
| 10: open by design | unchanged; see section 5 |

## 4. Validation

Before step 0, on the merged tree: `make lint`, `make privacy-gate`,
`make provenance-gate`, `make frozen-gate` (with the append-only gate), the
check targets of section 1, `make writers-audit`, and the test suite once
before the rebuilds. That run failed three tests of
`tests/test_v22_analysis_scripts.py` for the working-directory cause of
section 2, which was removed; the suite was not run again as a whole before
step 0. The suite at the closed head is step 4 of D107 (one fresh-clone run
of the full tier on the integration machine, two hosted jobs), and its
result is in the receipts and the ledger, not here.

## 5. Not done

- `prereg-v3` is not pushed. The certificate's sections hold and a local
  tag outside this clone was read as the recorded object
  (`verify-local`), but the verdict is `no_push`: the owner's decision
  file, a first-person acceptance of two named gate findings, is not on
  file, and the integration did not write it for the owner (D154).
- Nothing is uploaded to Hugging Face. Nothing was deposited or submitted.
  No pull request was opened.
- No episode was run, no provider was called, no open frontier cell
  advanced.
- No human false-positive verdict exists.
- The revenue-field choice is not made; seed 521 is not adopted.
- The D150 table is not in the paper.
- The minimal-lag order for the offline proof (`docs/HF_UPLOAD_RUNBOOK.md`)
  was not walked; `make hf-readiness` names the lagging row.
- `hillclimb/w7-integrated-malha` on the remote still does not contain its
  own closing record; wave 6 has none.
