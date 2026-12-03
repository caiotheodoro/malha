# Wave-13 integration report

Branch `hillclimb/w13-integrated-malha`, from `hillclimb/w12-integrated-malha`
at `62cec51bc`. Decision entry: D200. Dated 2026-12-03.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-13 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W13_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w13.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w13` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

Beside that check: `make closure-verify CLOSURE_WAVE=w13`. This report cannot
name the head that contains it.

## 1. Lanes

Ten lanes were offered. Ten were merged, each by a merge commit.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `w12-closure-slot-archive-design` | `6d071104f` | D190 | POST HOC: wave 11 archived from the objects of its slot commit; the hosted run of the wave-12 head stored; wave 12 stated as closed by wave 11's order; a moved receipt refused in the open wave's record, the runbook and a gate of `closure-verify` | `make slot-transition-check`, `make slot-transition-gate` inside `closure-verify`, `tests/test_slot_transition.py` |
| 2 | `final-head-flaky-zip-clock-fix` | `ceda26fdb` | D191 | POST HOC, tests only: the zips of the hosted-API doubles are written by one helper that reads no clock; the two-second failure reproduced with the clock as the only variable | `tests/test_fixed_zip.py`, `tests/test_final_head_evidence.py` |
| 3 | `third-party-final-head-evidence` | `a6a3b6eac` | D192 | POST HOC: the local final-head rows of a commit as one file a clone that holds the commit can verify; a tracked store only a descendant may add to; the gate of D168 unchanged | `make final-head-local-check`, `make final-head-export-rehearsal-check`, `tests/test_final_head_export.py` |
| 4 | `repro-pool-tesseract5-harness` | `2cd79dc90` | D193 | POST HOC: the pool check probes the Tesseract before any world is written; a refused environment has its own exit code and a receipt that cannot be read as a pass | `make repro-pool-env-check`, `make repro-pool-controls`, `tests/test_repro_pool_env.py` |
| 5 | `hf-viewer-loadability-caveat-close` | `43aa86e14` | D194 | POST HOC: the card names the lowest `datasets` version that loads its default config, copied from the receipt; the gate reads the committed card and stands before the upload gate | `make hf-viewer-loadability-check`, `make hf-viewer-loadability-gate`, `tests/test_hf_viewer_loadability.py` |
| 6 | `prereg-v3-owner-execution-completion` | `124c0f8f1` | D195 | POST HOC: controls the certificate and the packet gate let through are stopped; the packet gate reads the live records; verdict `no_push` | `make prereg-v3-certificate-check`, `make prereg-v3-packet-check`, `tests/test_prereg_v3_owner_packet.py`, `tests/test_prereg_v3_execution_certificate.py` |
| 7 | `fp-blind-adjudication-owner-packet` | `c29ec76e5` | D196 | POST HOC: the adjudicator who never returns, returns late or leaves cells empty, rehearsed on placeholder codes; four gaps of earlier tools recorded and not repaired; no verdict | `make fp-adjudication-absence-check`, `tests/test_v22_fp_adjudication_absence.py` |
| 8 | `revenue-field-migration-decision-deepening` | `84fcddfae` | D197 | POST HOC: readers, prose and training consequences of the revenue-field choice; equivalence assumptions attacked, some do not survive; byte-for-byte rollback; the decision in force executed: nothing adopted | `make revenue-field-deepening-check`, `make revenue-field-no-adoption`, `tests/test_revenue_field_decision_deepening.py` |
| 9 | `seed521-remediation-negative-result-deepening` | `37bbc54e7` | D198 | POST HOC: the engine-level correction of D182 priced as a row transform on committed rows; it is not a retroactive fix; the negative result stands | `make seed521-blast-radius-check`, `tests/test_v3x_seed521_blast_radius.py` |
| 10 | `adversarial-w12-release-scientific-audit` | `5dece7eff` | D199 | POST HOC: the wave-12 head attacked; a first-screen sentence of the README held to the field it reads, D183's crossed reading put into the first-read files, further conflict-marker lines refused | `make w12-adversarial-audit-check`, `tests/test_w12_adversarial_audit.py` |

Every lane numbered its entry D190. Lanes 2 to 10 were renumbered in merge
order on preparation commits (D067 rule); lane 1 is unchanged. The tail of
`docs/DECISIONS.md` after the wave-12 head is the lanes' entries in that
order, byte for byte apart from the number, then D200.

Each lane was read for: a diff under a frozen path (none: `make
frozen-gate`), deletions in `docs/DECISIONS.md` (none: the append-only gate),
a moved registered figure (none: every entry is post hoc and adds artifacts
of its own), a loosened test or gate (none found: edits to existing gates add
refusals; D191 changes how three test files write a zip and nothing under
`results/`, `scripts/` or `src/`), and its own check on the merged tree (last
column).

What the lanes' evidence is and is not, as each states it:

- D190 closes no head. Its gate refuses a tree whose slot still holds
  wave-11 receipts; this closing run is its first real use.
- D191's reproduction moves a fake clock; the integrator's red run of wave 12
  cannot be replayed and the entry says so.
- D192: a consistent bundle does not show that a run took place.
- D193 reproduces nothing. The tracked receipt records a refusal on a machine
  with another Tesseract.
- D194: the hub's viewer was not observed; nothing was uploaded.
- D195 leaves the verdict in force as it was: no push, awaiting the owner.
- D196 ran on placeholder codes; the four gaps it found are recorded, not
  repaired.
- D197 and D198 adopt nothing.
- D199 leaves two sentences of the paper and blog unqualified and says so.

## 2. Integration changes that are no lane's

- `results/provenance/frozen_bases.json`: the wave-12 integrated head
  appended (`scripts/frozen_base.py advance`).
- Rebuilt once by their own programs: the decision-range macro and tag
  statement, the PDFs and the arXiv manifest, the prereg-v3 owner package,
  execution pack, certificate and packet, the claim-readability record, and
  the generated records of lanes that state an entry number or hash a file
  another lane changed.
- D200 and this report.
- `closing_record.PUSHED_HEAD` of wave 13 is written by the wrapper in the
  walk, not typed.

## 3. The wave-12 verifier report

Verdict `ready`, no blocking finding. Its non-blocking findings:

| finding | what was done |
|---|---|
| 1: a test double stamped its zips with the clock | D191 |
| 2: the card does not say which `datasets` version its default config needs | D194; the block reaches the committed card at the index step of this closing run |
| 3: wave 12 has no closing record; wave 11 must be archived first | D190; this closing run is wave 13's |
| 4: the wave-11 closing took five walks, with red pushed heads | History; the rows stay in `results/ci/walks/w11.jsonl`. This run's failed walks and stopped calls, if any, are rows of `results/ci/walks/w13.jsonl` |
| 5: local final-head rows cannot be read by a third party | D192; both wave-12 runs are stored. The hosted run of the wave-12 head is stored by D190 |
| 6: the pool check cannot run on a machine without Tesseract 5 | D193 makes the refusal a named verdict; it does not reproduce |
| 7: owner items open by design | Unchanged (section 4) |

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w13`. Their rows are in the git directory
of the clone that made them (D168); `make final-head-export` (D192) writes
them as a file, and a tracked copy can only be stored by a later commit.

## 4. Open, and whose it is

- Owner: the `prereg-v3` push; the Hugging Face upload; arXiv; a human
  false-positive adjudication; the revenue-field choice; the seed-521 choice.
- Next wave: archive the wave-13 slot under D190's rule before any later
  record; store this head's hosted run and local rows.
- Not repaired: the four tool gaps D196 lists; the nine conflict base-marker
  lines in `docs/DECISIONS.md`; the unbuilt container file of D193.
