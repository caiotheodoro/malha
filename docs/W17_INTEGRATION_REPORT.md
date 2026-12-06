# Wave-17 integration report

Branch `hillclimb/w17-integrated-malha`, from `hillclimb/w16-integrated-malha`
at `b88177841`. Decision entry: D243. Dated 2026-12-06.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-17 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W17_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w17.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w17` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

Beside that check: `make closure-verify CLOSURE_WAVE=w17`. This report cannot
name the head that contains it.

## 1. Lanes

Ten lanes were offered. All ten produced pushed checkpoint branches and were
merged, each by a merge commit. No valid checkpoint branch was rejected.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `lane-check-workeronly-aggregate-closure` | `d8299f308` | D233 | POST HOC: sharded closed-wave lane-check evidence, byte applicability for superseded programs, promotion of checks whose wave-16 evidence holds, and generated worker-only coverage | `make lane-check-tier-check`; focused `tests/test_lane_check_tier.py` |
| 2 | `revenue-field-automation-integration-hardening` | `41978d652` | D234 | POST HOC: hardened cascade schema/pin/file-type/merge-conflict refusals and owner-choice scratch consequences; no adoption | `make revenue-field-cascade-check` after rebuilding the cascade in its own inferred order; focused tests |
| 3 | `release-metadata-not-cheaper-wording-repair` | `fdf5ab045` | D235 | POST HOC: release metadata and copy-ready abstract no longer give direction to the unresolved H5 contrast; the wording gate covers those surfaces | `make h5-first-read-wording-check`; focused wording tests |
| 4 | `adversarial-w16-closure-evidence-audit` | `ec1638329` | D236 | POST HOC: hostile wave-16 closure audit preserving exact-head hosted evidence and narrowing remaining evidence gaps | `make w16-adversarial-audit-check`; focused audit tests |
| 5 | `container-final-head-full-pool-evidence-deepening` | `25907ab68` | D237 | POST HOC: exact-image local sample container evidence at the wave-16 head plus a machine-readable evidence matrix; no full-pool claim | `make repro-pool-evidence-check`, `make repro-pool-container-check`; focused container tests |
| 6 | `final-head-local-row-export-tracking` | `9746af0a0` | D238 | POST HOC: immutable exact-head export/transport tracking; hosted-only wave-16 bundle tracked with the missing local row still visibly open | `make final-head-export-tracking-check`, export-store and transport-pin checks; focused tests |
| 7 | `seed521-owner-implementation-readiness` | `559fdc9b8` | D239 | POST HOC: machine-checked seed-521 execution-readiness inventory, conditional guard-neutral repair plan, missing-evidence matrix and consequences; no decision | `make seed521-execution-readiness-check`; focused tests |
| 8 | `fp-adjudication-owner-cascade-deepening` | `673e34f7a` | D240 | POST HOC: dependency cascades, rollback drills, consistency controls and exact operator agenda for human false-positive adjudication; no judgment | `make fp-adjudication-owner-cascade-verify`; focused tests |
| 9 | `owner-decision-consolidated-execution-dossier` | `53c735b1b` | D241 | POST HOC: one machine-checked dossier over all seven owner-blocked actions; no decision made | `make owner-decision-dossier-check`; focused tests |
| 10 | `h5-semantic-statistical-deepening-retry` | `e53124235` | D242 | POST HOC: statistical sensitivity, exact cost accounting, direct component comparison, multiplicity framing and mutation-tested generated wording controls for the H5 decomposition | `make h5-statistical-check`; focused statistical tests |

Every lane numbered its entry D233. Lanes 2 to 10 were renumbered in merge
order during integration (D067 rule); lane 1 is unchanged. The tail of
`docs/DECISIONS.md` after the wave-16 head is the lanes' entries in that
order, apart from the renumbering and integration corrections, then D243.

Each lane was read for: a diff under a frozen path (none), deletions in
`docs/DECISIONS.md` (none: the append-only gate), a moved registered figure
(none: every lane entry is post hoc), a loosened test or gate, and its own
check on the merged tree (last column). The lanes' evidence is evidence-quality,
reproducibility, auditability and operator-package improvement. D242 is a
scientific deepening but is explicitly post hoc; it moves no registered
reading.

## 2. Integration changes that are no lane's

- `results/provenance/frozen_bases.json`: the wave-16 integrated head was
  already appended by lanes that needed the append-only provenance record.
  Integration retained that append and independently measured an empty
  frozen-path diff from the wave-16 head.
- `scripts/lane_check_tier.py`: rows of the merged lanes were unioned without
  dropping a row; probes were rerun for every new or changed tier-relevant
  program; `docs/LANE_CHECK_TIER.md`,
  `results/lane_check_tier/COVERAGE.json` and
  `results/lane_check_tier/PROBE.json` were rebuilt by the lane-tier program.
- **A collision the lanes could not resolve separately.** D234 promoted
  `revenue-field-cascade-check` to the closed-head tier on wave-16 evidence,
  while D233 made experiment evidence applicable only to the recipe and
  entry-program bytes the current tree has. The hardened program bytes differ
  from the bytes the wave-16 experiment ran, so the strict combined rule
  refuses the promotion. Integration therefore keeps the hardening but leaves
  the check worker-only, awaiting a closed-wave experiment of the hardened
  bytes. This is stricter than either lane alone, not a weakening, and is
  recorded here rather than hidden. The same rule applies to
  `slot-handover-rehearsal-check`: integration typed the wave-16 hand-over pin
  into `results/ci/slot_handover.py`, so the wave-16 experiment no longer
  covers the current entry-program bytes and that check likewise waits for a
  closed-wave experiment.
- Lane entries were renumbered D233–D242 in merge order and the numbers were
  carried through Makefile text, lane-tier rows, scripts, tests and generated
  artifacts. Lane artifacts embedding their numbers were rebuilt by their own
  programs: the revenue-field cascade, release-metadata wording record,
  wave-16 audit, final-head tracking record, seed-521 readiness packet,
  false-positive adjudication cascade and owner-decision dossier.
- Because integration moved declared inputs of the exploratory revenue-field
  artifacts, the cascade was rebuilt in the detector's order: migration
  rehearsal, decision deepening, execution deepening, then the cascade
  report. This is freshness maintenance of exploratory artifacts; no
  revenue-field option is adopted.
- Wave 16 was archived in `results/ci/w16/`; `closing_record.py` and
  `receipt_index.py` name it and name wave 17 as the open wave. The hosted
  final-head run of wave 16 is stored before the archive under
  `results/ci/final_head/w16/`; the exact-head hosted-only export bundle
  remains under `results/ci/final_head_local/`. No local wave-16 row was
  reconstructed or invented; the tracking record remains open on that point.
- `results/ci/slot_transition/` and the receipt index were regenerated after
  the archive. `make slot-transition-gate` now correctly refuses the wave-16
  receipts left in the slot as moved evidence until wave 17 replaces them.
- `results/ci/evidence_atomicity/`, the skip reconciliation and the skip
  profile rendering were regenerated after the archive by their own programs.
- Closure tests that state the open wave advanced from wave 16 to wave 17.
  `tests/test_closing_record_pushed_head.py` remains the designed open-wave
  failure between the archive and the `pushed` step of the order and is left
  unedited.
- D243 and this report.
- `closing_record.PUSHED_HEAD` of wave 17 is written by the wrapper in the
  walk, not typed.

## 3. The wave-16 verifier report

Verdict `ready`, no blocking finding. Its numbered non-blocking findings:

| finding | what was done |
|---|---|
| 1: full-pool, hosted/third-party and exact-final-head container evidence absent | D237 added exact-image local sample evidence at the wave-16 final head and a machine-readable matrix. Full-pool, hosted and third-party reproduction remain absent and undisguised. |
| 2: lane-check aggregation incomplete | D233 closed the wave-16 experiment evidence for the closing-layer readers and machine-checked worker-only justifications. Integration's stricter byte-applicability reconciliation leaves hardened `revenue-field-cascade-check` awaiting a new closed-wave experiment; aggregation is improved, not complete. |
| 3: release metadata/copy-ready abstract carried unsupported directional H5 wording | D235 repaired the wording and extended the gate; D236 independently audits the correction. Nothing was submitted. |
| 4: exact-final-head local rows clone-local and not exported for wave 16 | D238 tracks the exact-head export/transport evidence immutably. The tracked bundle is hosted-only; the original local row remains absent and the generated record says OPEN rather than hiding it. |
| 5: owner items open | D239–D241 deepen execution evidence and consolidated consequences. No owner item is decided or acted on. |
| 6: h5 semantic/statistical lane absent in wave 16 | D242 is the retry and is merged as post hoc statistical deepening. It does not alter registered evidence. |

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w17`. Their rows are in the git directory
of the clone that made them (D168); `make final-head-export` writes them as
a file and the transport machinery of D227 can pin that file only in a later
commit.

## 4. Open, and whose it is

- Owner: the `prereg-v3` push; the Hugging Face upload; arXiv; a human
  false-positive adjudication; the revenue-field choice; the seed-521
  choice; whether `fp-close` stays pointed at the guarded close (D208).
- Next wave: archive the wave-17 slot in the order `make slot-handover-plan`
  prints before any later record; store this head's hosted run, with every
  attempt if it is run again, and its local rows.
- Not repaired: full-pool container reproduction; hosted or third-party
  container reproduction; exact-final-head container evidence; the original
  wave-16 local final-head row; a closed-wave experiment of the hardened
  revenue-field cascade program; a closed-wave experiment of the current
  slot-handover program; the two lost wave-13 bundles D203 names.
