# Wave-16 integration report

Branch `hillclimb/w16-integrated-malha`, from `hillclimb/w15-integrated-malha`
at `00df87dc6`. Decision entry: D232. Dated 2026-12-05.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-16 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W16_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w16.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w16` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

Beside that check: `make closure-verify CLOSURE_WAVE=w16`. This report cannot
name the head that contains it.

## 1. Lanes

Ten lanes were offered. Nine produced pushed checkpoint branches and were
merged, each by a merge commit. The h5 semantic/statistical lane failed in
its worker session before producing a branch or checkpoint evidence and was
not merged.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `lane-check-aggregate-coverage-design` | `de71ef86c` | D223 | POST HOC: worker-only lane-check rows carry machine-checked justifications; byte-for-byte adjudication rehearsals join the receipt tier; coverage is generated | `make lane-check-tier-check`, `make lane-check-tier-controls`, `tests/test_lane_check_tier.py` |
| 2 | `container-final-head-full-pool-evidence` | `3c3898a1d` | D224 | POST HOC: exact-image local sample container evidence at the wave-15 head and machine-readable sample/full boundaries; no full-pool claim | `make repro-pool-container-check`, `make repro-pool-container-controls`, `tests/test_repro_pool_container.py` |
| 3 | `closure-fixedpoint-branch-ergonomics` | `3b5e07893` | D225 | POST HOC: fixed-point branch refusals name the exact branch, origin ref and fresh-clone repair; strictness unchanged | focused `tests/test_closure_fixedpoint.py` controls |
| 4 | `stopped-local-receipt-row-semantics` | `7d9d9729f` | D226 | POST HOC: new stopped closure rows carry typed completion evidence while historical rows and bytes are not rewritten | `make closure-step-semantics-check`, `tests/test_closure_step_semantics.py` |
| 5 | `final-head-export-ref-trust-hardening` | `76afcb9b2` | D227 | POST HOC: the wave-15 final-head export bundle is tracked append-only; transport refs are pinned to immutable object identities; moved refs are detectable | `make final-head-transport-check`, `make final-head-transport-scope-check`, `tests/test_final_head_transport.py` |
| 6 | `fp-adjudication-execution-automation` | `e77b8de32` | D228 | POST HOC: owner preconditions, operator-next output, returned-CSV validation, drills and regeneration automation; no verdict exists | `make fp-adjudication-execution-automation-verify`, `tests/test_v22_fp_adjudication_execution_automation.py` |
| 7 | `revenue-field-cascade-automation` | `54d00b26a` | D229 | POST HOC: declared pins of the revenue-field artifact cascade are compared, rebuild order inferred, and drift rehearsed in scratch | `make revenue-field-cascade-check`, focused `tests/test_revenue_field_execution_deepening.py` |
| 8 | `seed521-decision-consequence-science` | `a5fcd8f0b` | D230 | POST HOC: generated seed-521 owner-decision consequence ledger; negative result preserved; nothing adopted | `make seed521-decision-consequence-check`, `tests/test_v3x_seed521_decision_consequence.py` |
| 9 | `adversarial-w15-closure-receipts-audit` | `f202cd336` | D231 | POST HOC: hostile audit of wave-15 closure/receipts, byte-carried export evidence, detailed hosted observation, residual gaps gated | `make w15-adversarial-audit-check`, `tests/test_w15_adversarial_audit.py` |

Every lane numbered its entry D223. Lanes 2 to 9 were renumbered in merge
order during integration (D067 rule); lane 1 is unchanged. The tail of
`docs/DECISIONS.md` after the wave-15 head is the lanes' entries in that
order, apart from the renumbering and integration corrections, then D232.

Each lane was read for: a diff under a frozen path (none), deletions in
`docs/DECISIONS.md` (none: the append-only gate), a moved registered figure
(none: every lane entry is post hoc), a loosened test or gate, and its own
check on the merged tree (last column). No valid checkpoint branch was
rejected. The one absent/failed lane is not evidence and is not merged.

What the lanes' evidence is and is not, as each states it:

- D223 is aggregate-coverage wiring. It does not turn worker-only checks
  into aggregated ones and does not manufacture the missing closed-wave
  experiments.
- D224 is local sample container evidence only. It is not hosted, not
  third-party, not full-pool reproduction, and not exact evidence for the
  wave-16 head.
- D225 improves refusal ergonomics only; the branch rule is unchanged.
- D226 types future row semantics and migrates historical rows only in
  additive generated artifacts. The wave-15 ledger and outcome bytes are not
  rewritten.
- D227 binds mutable transport references to immutable git objects and
  keeps red rows visible; it does not prove that a host never moved and
  restored a ref, nor that a local pytest execution took place.
- D228 automates execution around human adjudication but creates no owner
  decision, rater answer, adjudicator answer, verdict or model judgment.
- D229 detects cascade staleness and ordering; it does not execute heavy
  artifact builders or choose the revenue field.
- D230 inventories consequences and evidence gaps of the seed-521 choice;
  it recommends and decides nothing.
- D231 is an audit of wave 15, not a rewrite of its ledger and not proof
  that hosted execution can be read again in the same state.

## 2. Integration changes that are no lane's

- `results/provenance/frozen_bases.json`: D224 had already appended the
  wave-15 integrated head. Integration retained that append-only record and
  independently measured an empty frozen-path diff from the wave-15 head.
- Wave 15 archived in `results/ci/w15/`; `closing_record.py` and
  `receipt_index.py` name it and name wave 16 as the open wave. The hosted
  final-head run of wave 15 is stored before the archive under
  `results/ci/final_head/w15/`; the exact-head local export bundle remains
  under `results/ci/final_head_local/`.
- `results/ci/slot_handover.py`: the wave-15 pushed head typed in the
  hand-over table. `results/ci/final_head_evidence.py`: the final hosted run
  pinned. The pin and storage are integration bookkeeping/evidence continuity,
  not a new validation run.
- `scripts/lane_check_tier.py`: rows of the merged lanes unioned without
  dropping a row; worker-only rows gained machine-checked justifications;
  probes rerun for the changed or new check programs;
  `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/COVERAGE.json` and
  `results/lane_check_tier/PROBE.json` rebuilt.
- Lane entries renumbered D223–D231 in merge order and the number carried
  through Makefile text, scripts, tests and generated artifacts. Generated
  lane artifacts whose inputs moved were rebuilt by their own programs:
  closure-step semantics, false-positive adjudication execution automation,
  the seed-521 consequence ledger, the wave-15 adversarial audit, and the
  final-head transport closure scope.
- The dependent revenue-field cascade rebuilt in the detector's order:
  migration rehearsal, decision deepening, execution deepening, then the
  cascade report. This is freshness maintenance of exploratory artifacts;
  no owner option is adopted.
- The first closing attempts exposed integration wiring that the lanes had
  not carried forward: the generated provenance decision range still ended
  at D222, and the committed paper PDFs and arXiv manifest were therefore
  not the rendering of the merged source. The provenance statement and
  macro were regenerated by their own program, both PDFs were rebuilt with
  the paper toolchain, and the arXiv manifest was rebuilt and checked. The
  first full local receipt then exposed three more wiring gaps of the same
  kind: the wave-15 adversarial-audit skip site was not declared in the
  skip-site list, the archived skip reconciliation and evidence-atomicity
  renderings were still those before the wave-15 archive, and the seed-521
  owner-readiness rehearsal still recorded the pins of the pre-merge tree.
  The first two generated records were rebuilt by their own programs; the
  readiness rehearsal was rebuilt by its own program, not edited by hand.
  The stopped and failed rows of those attempts remain in
  `results/ci/walks/w16.jsonl`; none is evidence for or against the final
  head.
- Closure tests that state the open wave advanced from wave 15 to wave 16.
  `tests/test_closing_record_pushed_head.py` fails on any tree between the
  archive and the `pushed` step of the order, because the open wave has no
  pushed-head entry until that step writes one; it is left unedited.
- D232 and this report.
- `closing_record.PUSHED_HEAD` of wave 16 is written by the wrapper in the
  walk, not typed.

## 3. The wave-15 verifier report

Verdict `ready`, no blocking finding. Its numbered non-blocking findings:

| finding | what was done |
|---|---|
| 1: wave-15 container receipt stale for final inputs; full-pool/final-head container evidence standing debt | D224 refreshed exact-input local sample evidence at the wave-15 integrated head with machine-readable boundaries; full-pool/final-head container evidence remains absent and undisguised |
| 2: most lane-check targets worker-only | D223 makes the coverage denominator and machine-checked justifications explicit, promotes the cheap byte-for-byte adjudication rehearsals, and leaves the checks needing closed-wave evidence outside rather than manufacturing promotion |
| 3: stopped-early local receipt rows recorded as `step_failed` without row-level nuance | D226 adds typed completion evidence for new rows and additive migration artifacts for historical rows without rewriting the append-only ledger |
| 4: owner items open by design | Unchanged (section 4); D228/D229/D230 deepen execution and consequence packages without deciding |
| 5: branch-name sensitivity of closure-fixedpoint check | D225 improves the refusal text and repair instructions while keeping strictness |

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w16`. Their rows are in the git directory
of the clone that made them (D168); `make final-head-export` writes them as
a file and the transport machinery of D227 can pin that file only in a
later commit.

## 4. Open, and whose it is

- Owner: the `prereg-v3` push; the Hugging Face upload; arXiv; a human
  false-positive adjudication; the revenue-field choice; the seed-521
  choice; whether `fp-close` stays pointed at the guarded close (D208).
- Next wave: archive the wave-16 slot in the order `make slot-handover-plan`
  prints before any later record; store this head's hosted run, with every
  attempt if it is run again, and its local rows.
- Not repaired: full-pool container reproduction; hosted or third-party
  container reproduction; exact final-head container evidence; the missing
  closed-head experiments that would promote the results/ci-reading lane
  checks; the release-metadata/submission-abstract H5 wording gap surfaced
  by D231; the two lost wave-13 bundles D203 names.
