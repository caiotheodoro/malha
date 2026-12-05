# Wave-15 integration report

Branch `hillclimb/w15-integrated-malha`, from `hillclimb/w14-integrated-malha`
at `fb33f4917`. Decision entry: D222. Dated 2026-12-05.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-15 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W15_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w15.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w15` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

Beside that check: `make closure-verify CLOSURE_WAVE=w15`. This report cannot
name the head that contains it.

## 1. Lanes

Ten lanes were offered. Ten were merged, each by a merge commit.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `revenue-field-lineage-rebuild-tier-repair` | `8bafc36a0` | D212 | POST HOC: the lineage census counts priced rows, scans but does not count closing-order files, and has a seconds freshness tier beside the strong rebuild | `make revenue-field-lineage-census-check`, `tests/test_revenue_field_lineage.py` |
| 2 | `revenue-field-rehearsal-rebuild-tier-repair` | `4a608bef8` | D213 | POST HOC: the migration rehearsal is rebuilt at the wave-14 tree, its cheap and strong tiers are separated, and ordering controls are expanded | `scripts/revenue_field_migration_rehearsal.py check --no-recompute`, `tests/test_revenue_field_migration_rehearsal.py` |
| 3 | `seed521-owner-readiness-drift-repair` | `eb1e1f65a` | D214 | POST HOC: the readiness rebuild drift is diagnosed as scratch-clone ref contamination and confined by deterministic ref hygiene; the negative result stands | `make seed521-owner-readiness-check`, `tests/test_v3x_seed521_owner_readiness.py` |
| 4 | `paper-blog-not-cheaper-wording-repair` | `f616f8cbd` | D215 | POST HOC: the three paper/blog sentences for a `not_resolved` H5 contrast are direction-neutral and anchored to artifact intervals | `make h5-first-read-wording-check`, `tests/test_h5_first_read_wording.py` |
| 5 | `repro-pool-final-head-container-evidence` | `8f153275a` | D216 | POST HOC: exact-image container controls, unignored-file refusal, separate sample/full programs, and current-input sample evidence; no full-pool claim | `make repro-pool-container-check`, `make repro-pool-container-controls`, `tests/test_repro_pool_container.py` |
| 6 | `wave14-slot-final-head-archival-design` | `a3198bbcb` | D217 | POST HOC: the wave-14 hand-over is rehearsed, exported final-head rows are stored append-only, and archival refuses uncommitted or edited stored hosted evidence | `make slot-handover-rehearsal-check HANDOVER_WAVE=w14`, `tests/test_slot_handover.py` |
| 7 | `arxiv-packaging-nongating-repairs` | `f3e21039b` | D218 | POST HOC: copy-ready abstract packaging input, independent unused-macro pruning in the staged package, and exact rederivation of the five v1 tables | `make arxiv-check`, `make paper-preflight-check`, `tests/test_v1_paper_tables.py` |
| 8 | `fp-adjudication-human-package-deepening` | `b47d58db7` | D219 | POST HOC: an exact operator packet, missing-data audit, and synthetic reveal/import/rollback rehearsals; no human verdict exists | `make fp-adjudication-human-package-verify`, `tests/test_v22_fp_adjudication_human_package.py` |
| 9 | `revenue-field-owner-decision-package-deepening` | `c82811a60` | D220 | POST HOC: exact freshness closure, rollback rehearsal, H5 sensitivity, and implementation transcripts of the revenue-field choice; nothing adopted | `make revenue-field-execution-check`, `tests/test_revenue_field_execution_deepening.py` |
| 10 | `adversarial-w14-closure-receipts-audit` | `051926757` | D221 | POST HOC: hostile audit of the wave-14 fixed point, byte-for-byte final-head export evidence, red intermediate runs surfaced, loopholes named | `make w14-adversarial-audit-check`, `tests/test_w14_adversarial_audit.py` |

Every lane numbered its entry D212. Lanes 2 to 10 were renumbered in merge
order during integration (D067 rule); lane 1 is unchanged. The tail of
`docs/DECISIONS.md` after the wave-14 head is the lanes' entries in that
order, apart from the renumbering and integration corrections, then D222.

Each lane was read for: a diff under a frozen path (none: `make
frozen-gate`), deletions in `docs/DECISIONS.md` (none: the append-only gate),
a moved registered figure (none: every lane entry is post hoc), a loosened
test or gate, and its own check on the merged tree (last column). No lane was
rejected.

What the lanes' evidence is and is not, as each states it:

- D212 and D213 repair freshness evidence for exploratory owner-decision
  artifacts; they decide no revenue-field question.
- D214 repairs the reproduction protocol of the seed-521 readiness artifact;
  the negative result and every negative reading stand.
- D215 changes wording only. No H5 field, interval or registered reading
  moves, and nothing is submitted.
- D216 is local sample container evidence, not hosted evidence, not exact
  evidence for every later commit, and not full-pool reproduction.
- D217 designs and rehearses the hand-over; the archive commits are the
  integration's.
- D218 packages locally. No arXiv submission, tag, deposit or publication
  was made.
- D219 writes no verdict. The human false-positive adjudication has not
  started because the owner decision and human files are absent.
- D220 generates transcripts and measurements only. No patch is applied and
  no owner option is chosen.
- D221 is an audit of the wave-14 head, not proof that the runs took place
  and not a rewrite of the append-only ledger.

## 2. Integration changes that are no lane's

- `results/provenance/frozen_bases.json`: the wave-14 integrated head
  appended (`scripts/frozen_base.py advance`); `make frozen-gate` then
  passed against every recorded base, sealed inputs included.
- Wave 14 archived in `results/ci/w14/`; `closing_record.py` and
  `receipt_index.py` name it and name wave 15 as the open wave. The hosted
  final-head run of wave 14 is stored before the archive under
  `results/ci/final_head/w14/`; the red local row is retained and visible.
- `scripts/lane_check_tier.py`: rows of the lanes merged without dropping a
  row; probes rerun for the changed or new check programs;
  `docs/LANE_CHECK_TIER.md` and `results/lane_check_tier/PROBE.json`
  rebuilt.
- The dependent revenue-field cascade rebuilt in order:
  `make revenue-field-deepening`, then `make revenue-field-execution`; the
  census and execution checks passed after that rebuild.
- `scripts/w14_adversarial_audit.py`: two style defects repaired without
  changing the audit's meaning, and the audit rebuilt; its check passes.
- `scripts/prereg_v3_execution_pack.py`: D214's scratch-clone ref deletion is
  declared as the scratch-only ref write it is; the execution pack,
  certificate and owner packet are rebuilt. No push or tag is permitted by
  this, and the certificate still reads `no_push` awaiting the owner.
- Closure tests that state the open wave advanced from wave 14 to wave 15.
  `tests/test_closing_record_pushed_head.py` fails on any tree between the
  archive and the `pushed` step of the order, because the open wave has no
  pushed-head entry until that step writes one; it is left unedited.
- Rebuilt once by their own programs where their inputs moved: the wording,
  qualification and claim-readability records, the decision-range macro and
  tag statement, both PDFs, the arXiv manifest and preflight.
- Rebuilt again after the wave-14 frozen base and archive changed their
  input pins: the migration rehearsal, the seed-521 readiness rehearsal, and
  the revenue-field deepening/execution cascade. The seed-521 report now
  names the wave-14 base in its negative-control readings; nothing about the
  owner choice changes.
- An exploratory `make validate` begun before those rebuilds was stopped at
  24% of pytest after the rebuilds changed the tree it was measuring. It is
  not evidence for or against the final head. The closing order's fresh
  receipt and the D168 final-head runs are the evidence this report waits
  for; the one failure already visible in that partial run was the expected
  open-wave `PUSHED_HEAD` test named above.
- During the first closing walk, the narrow closure-test read found one
  missing integration wiring item and one stale generated record: D221's
  shallow-clone skip site was not declared in `scripts/skip_reconciliation.py`,
  and the skip reconciliation had not been rendered again after the wave-14
  archive. The declaration was added without changing what may skip, the
  reconciliation was regenerated by its own program, and
  `tests/test_skip_reconciliation.py` passes. The red walk-1 local receipt
  remains in the walk ledger and failed-evidence copies.
- D222 and this report.
- `closing_record.PUSHED_HEAD` of wave 15 is written by the wrapper in the
  walk, not typed.

## 3. The wave-14 verifier report

Verdict `ready`, no blocking finding. Its numbered non-blocking findings:

| finding | what was done |
|---|---|
| 1: three strong artifact rebuild checks fail | D212 repairs lineage, D213 repairs the migration rehearsal, D214 repairs seed-521 readiness; dependent artifacts rebuilt in cascade at integration |
| 2: paper/blog say "not cheaper" for a `not_resolved` contrast | D215; the wording gate anchors the neutral clauses and the PDFs are rebuilt |
| 3: D201 is not final-head or full-pool reproduction | D216 strengthens exact-image and scope boundaries and adds current-input local sample evidence without claiming full-pool or hosted reproduction |
| 4: final-head evidence continuity and wave-14 archival | D217 plus the integration's stored hosted run, stored local export rows, archive commits and rendered index/transition records |
| 5: owner items open by design | Unchanged (section 4); D219 and D220 prepare adjudication and revenue-field execution without deciding |
| 6: non-gating arXiv limitations | D218; the manifest/preflight are regenerated locally and nothing is submitted |

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w15`. Their rows are in the git directory
of the clone that made them (D168); `make final-head-export` writes them as
a file and `make final-head-carry-out` (D203) puts that file under a ref; a
tracked copy can only be stored by a later commit.

## 4. Open, and whose it is

- Owner: the `prereg-v3` push; the Hugging Face upload; arXiv; a human
  false-positive adjudication; the revenue-field choice; the seed-521
  choice; whether `fp-close` stays pointed at the guarded close (D208).
- Next wave: archive the wave-15 slot in the order `make slot-handover-plan`
  prints before any later record; store this head's hosted run, with every
  attempt if it is run again, and its local rows.
- Not repaired: the conflict base-marker lines in `docs/DECISIONS.md`
  (append-only); the two lost wave-13 bundles D203 names; full-pool
  container reproduction; hosted or third-party container reproduction.
