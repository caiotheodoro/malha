# Wave-14 integration report

Branch `hillclimb/w14-integrated-malha`, from `hillclimb/w13-integrated-malha`
at `d1f32ae39`. Decision entry: D211. Dated 2026-12-04.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-14 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W14_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w14.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w14` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

Beside that check: `make closure-verify CLOSURE_WAVE=w14`. This report cannot
name the head that contains it.

## 1. Lanes

Ten lanes were offered. Ten were merged, each by a merge commit.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `tesseract5-repro-pool-container-harness` | `be68dee66` | D201 | POST HOC: the container file of D193 built from a commit and the pool sample run inside it without network, with a tracked local receipt; the first image matched no world and the entry says why | `make repro-pool-container-check`, `make repro-pool-container-controls`, `tests/test_repro_pool_container.py` |
| 2 | `aggregate-gate-new-targets` | `d3c9252fd` | D202 | POST HOC: every make target added after the wave-12 head is a step of a receipt tier, a gate of `closure-verify`, held by a suite test, or stated as worker-only with the reason | `make lane-check-tier-check`, `make lane-check-tier`, `make lane-check-tier-closed`, `tests/test_lane_check_tier.py` |
| 3 | `final-head-row-archival-w13` | `4f3c94013` | D203 | POST HOC: the local final-head rows carried out of a git directory under a ref; the order of a slot hand-over printed and rehearsed; two bundles of the wave-13 head named as held by no file | `make slot-handover-plan HANDOVER_WAVE=w13`, `make slot-handover-rehearsal-check`, `tests/test_slot_handover.py` |
| 4 | `cancelled-attempt-hosted-run-record` | `266ad178a` | D204 | POST HOC: every attempt of the hosted run of the wave-13 head stored, the cancelled one included, with which attempt uploaded which receipt | `make run-attempts-check`, `tests/test_run_attempts.py` |
| 5 | `revenue-field-deepening-census-fix` | `26a87cb72` | D205 | POST HOC: the census of the D197 report counts no prose under `results/ci/`, so the closing order no longer makes the record stale; what is left out is printed | `make revenue-field-deepening-census-check`, `make revenue-field-deepening-check`, `tests/test_revenue_field_decision_deepening.py` |
| 6 | `readme-not-resolved-wording-correction` | `ffbcd2965` | D206 | POST HOC: the README sentence about the slice without the date-format class says `not_resolved`, as its field does | `make h5-first-read-wording-check`, `tests/test_h5_first_read_wording.py` |
| 7 | `paper-blog-not-wording-qualification` | `5370757bc` | D207 | POST HOC: the paper and blog sentences carry the same qualification; the committed PDF is read where `pdftotext` exists | `make h5-wording-qualification-check`, `tests/test_h5_wording_qualification.py` |
| 8 | `fp-adjudication-tool-gap-repair` | `7f8c55657` | D208 | POST HOC: the four tool gaps D196 recorded are repaired behind a guard; no verdict exists and none is written | `make fp-adjudication-guard-check`, `make fp-adjudication-guard-verify`, `tests/test_v22_fp_adjudication_guard.py` |
| 9 | `seed521-owner-decision-implementation-readiness` | `806486c81` | D209 | POST HOC: what each owner choice about seed 521 would execute, rehearsed on copies; nothing is chosen | `make seed521-owner-readiness-check`, `tests/test_v3x_seed521_owner_readiness.py` |
| 10 | `adversarial-w13-closure-release-audit` | `f822ff103` | D210 | POST HOC: the wave-13 head attacked: the re-run of its hosted run, the census, the first screen, the unaggregated targets, a refused probe | `make w13-adversarial-audit-check`, `tests/test_w13_adversarial_audit.py` |

Every lane numbered its entry D201. Lanes 2 to 10 were renumbered in merge
order on preparation commits (D067 rule); lane 1 is unchanged. The tail of
`docs/DECISIONS.md` after the wave-13 head is the lanes' entries in that
order, byte for byte apart from the number, then D211.

Each lane was read for: a diff under a frozen path (none: `make
frozen-gate`), deletions in `docs/DECISIONS.md` (none: the append-only gate),
a moved registered figure (none: every entry is post hoc), a loosened test or
gate, and its own check on the merged tree (last column).

Lane 10 overlapped lanes 5 and 6: it carried its own change of the census,
of the README sentence and of the sentence constant of
`scripts/w12_adversarial_audit.py`. The merged tree keeps the dedicated
lanes' versions of those files and lane 10's audit, record and tests. Two
assertions of lane 10's tests were written against its own variants and were
changed (D211 says which and why); no gate rule was dropped.

What the lanes' evidence is and is not, as each states it:

- D201's receipt is of one machine, one image and one commit. It was not
  made again at the integration.
- D202 places targets; a worker-only row is a statement that no gate runs
  the target, not a pass.
- D203 recovers nothing: the two bundles it names are lost.
- D204 stores what the API returned; the cancelled attempt does not count
  as a validation run.
- D205 changes what the census counts. The record of the wave-13 head was
  stale at that head and stays so in history.
- D206 and D207 change wording only; no number moves.
- D208 writes no verdict. No human adjudicated anything.
- D209 rehearses on copies and adopts nothing.
- D210 is an audit of the wave-13 head, not of this one.

## 2. Integration changes that are no lane's

- `results/provenance/frozen_bases.json`: the wave-13 integrated head
  appended (`scripts/frozen_base.py advance`).
- `results/ci/final_head_evidence.py`: the pin of the wave-13 run, and the
  rule for a run that was run again (D211); `tests/test_final_head_rerun.py`.
  The run is stored in `results/ci/final_head/w13/`.
- Wave 13 archived in `results/ci/w13/`; `closing_record.py` and
  `receipt_index.py` name it and name wave 14 as the open wave.
- `scripts/skip_reconciliation.py`: one cause and three sites.
- `scripts/lane_check_tier.py`: rows for the targets of the other lanes.
- The two changed assertions of lane 10's tests and the two fields its
  audit gained.
- Tests: those of the closing order and of the slot name wave 14 as the
  open wave; the hand-over test reads the archived wave; the D207 paragraph
  and the no-docker step of the D201 test (D211 says what failed and why).
  `tests/test_closing_record_pushed_head.py` fails until the `pushed` step
  of the order writes the entry of wave 14, and is not edited.
- The order was walked twice. The head walk 1 closed had one red test, the
  hand-over test as rewritten here; it is repaired and D211 says how. The
  ledger and `results/ci/W14_CLOSING_OUTCOME.md` carry both walks.
- Rebuilt once by their own programs: the decision-range macro and tag
  statement, the PDFs, the arXiv manifest and preflight, the
  claim-readability record, the record of run attempts, the D210 audit, the
  revenue-field deepening report, the seed-521 readiness report.
- D211 and this report.
- `closing_record.PUSHED_HEAD` of wave 14 is written by the wrapper in the
  walk, not typed.

## 3. The wave-13 verifier report

Verdict `ready`, no blocking finding. Its non-blocking findings:

| finding | what was done |
|---|---|
| 1: `revenue-field-deepening-check` stale at the final head | D205; the report was built again once on the merged tree, before the order |
| 2: the README says "is not cheaper" where the field reads `not_resolved` | D206 |
| 3: paper and blog sentences unqualified | D207; both PDFs rebuilt |
| 4: the cancelled first attempt of the final-head hosted run is in no file | D204; the run is stored with the rule of D211 |
| 5: the tracked pool receipt is a refusal and the container file was unbuilt | D201 |
| 6: local final-head rows only in git directories; the slot must be archived | D203; wave 13 archived in the order it prints |
| 7: new check targets in no aggregate gate | D202, with the rows D211 adds |
| 8: owner items open by design | Unchanged (section 4); D208 repairs the four tool gaps, D209 prepares the seed-521 choice |

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w14`. Their rows are in the git directory
of the clone that made them (D168); `make final-head-export` writes them as
a file and `make final-head-carry-out` (D203) puts that file under a ref; a
tracked copy can only be stored by a later commit.

## 4. Open, and whose it is

- Owner: the `prereg-v3` push; the Hugging Face upload; arXiv; a human
  false-positive adjudication; the revenue-field choice; the seed-521
  choice; whether `fp-close` stays pointed at the guarded close (D208).
- Next wave: archive the wave-14 slot in the order `make slot-handover-plan`
  prints before any later record; store this head's hosted run, with every
  attempt if it is run again, and its local rows.
- Not repaired: the conflict base-marker lines in `docs/DECISIONS.md`
  (append-only); the two lost bundles D203 names.
