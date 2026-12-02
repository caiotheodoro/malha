# Wave-10 integration report

Branch `hillclimb/w10-integrated-malha`, from `hillclimb/w9-integrated-malha`
at `5cb5770d2aeb0003cd34e9c4257e9428d1a2300d`. Decision entry: D165.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-10 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W10_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w10.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w10` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

The presence of `results/ci/W10_CLOSING.md`,
`results/ci/W10_CLOSING_OUTCOME.md` or `results/ci/RELEASE_CLOSURE.md` shows
nothing by itself (D135): the checks are the test. Beside the one named above
they are `make release-order`, `make release-closure-check` and
`make closure-verify CLOSURE_WAVE=w10`. The closing record
`results/ci/W10_CLOSING.md` names the commit the receipts were run on and the
commit origin held when they were run; this report, being source, names
neither.

## 1. Lanes

Ten lanes were offered. Ten were merged. None was rejected.

| merge order | lane | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|
| 1 | `closure-fixedpoint-refusal-ledger` | D155 | the wrapper judges a step with the files on disk, pushes its last commits or says which are missing, and writes a call that stops inside a walk as a ledger row; the three faults of the wave-9 closing reproduced in scratch repositories; a post hoc record of the wave-9 calls that stopped | `tests/test_closure_fixedpoint.py`, `tests/test_closure_fixedpoint_refusals.py`, `make closure-stopped-calls-posthoc-check`; first real use is this wave's closing run |
| 2 | `hf-offline-proof-lag-repair` | D156 | the offline proof is a layer of the closing order (step 3b); `make release-order` calls no head closed while the package section is about another commit than the index's | `tests/test_release_ordering.py`, `make hf-readiness`, `make hf-offline-proof-check` after step 3b |
| 3 | `final-head-evidence-ci-tier` | D157 | the wave-9 final head pinned; a pinned run not stored is pending while its wave is open and a failure once archived; the final-head check is a step of the extended and full tiers; a receipt is held to the step list of its commit | `make ci-final-head-check`, `tests/test_final_head_evidence.py`, `tests/test_ci_validate.py` |
| 4 | `skip-profile-reconciliation` | D158 | each declared skip site followed to the tests it can stop; the local, hosted and outside-reader clones of the wave-9 receipt commit rebuilt and asked what they skip | `make skip-profile-check`, `make skip-reconcile-check` |
| 5 | `h5-guard-sensitivity-hardening` | D159 | POST HOC: the guards of the D150 build are a table; an unreadable field or an empty slice is a guard that does not hold; a second script mutates artifact and rows and records what is refused | `make h5-counterfactual-check`, `make h5-guard-sensitivity-check` |
| 6 | `training-count-claim-gate` | D160 | the episode count of the training paragraph gets the artifact that produces it and a gate that reads README and abstract both ways and refuses a stale paper | `make training-claim-check` after the PDFs are rebuilt |
| 7 | `revenue-field-owner-decision-deepening` | D161 | POST HOC: both revenue fields traced into the filings; every committed priced row read; each option of the D136 draft applied and reversed on a scratch copy; nothing decided | `make revenue-field-lineage-check`, `make revenue-field-owner-check`, `make revenue-field-decision-check` |
| 8 | `seed521-lineage-migration-package` | D162 | POST HOC: the correction draft built over the whole designs; both migration paths walked forward and back in a scratch clone; the owner's choice in one generated package; nothing adopted | `make seed521-owner-check`, `make seed521-lineage-check` |
| 9 | `fp-blind-review-execution-infrastructure` | D163 | what the hand review needs before a person starts, run on placeholder codes; go / no-go reading, in force `no_go`; no human verdict | `make fp-execution-check`, `make fp-execution-preflight` (exit 2 expected) |
| 10 | `adversarial-w9-release-audit` | D164 | the wave-9 head read against its claims; one paper sentence corrected; three more first-read files and the availability paragraph held by tests | `tests/test_w10_adversarial_audit.py`, `make release-order-check` |

Every lane appended its entry as D155. They were renumbered in merge order
on preparation commits (D067 rule); lane 1 is unchanged.

Each lane was read for: a diff under a frozen path (none: `git diff
--name-only 5cb5770d2 HEAD` lists nothing under `src/`, `taxonomy.json`,
`CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`), deletions in
`docs/DECISIONS.md` (none; `make append-only-gate`), a moved registered
figure (none: D159, D161 and D162 add post hoc artifacts of their own and
edit no committed row), a loosened test, and its own check target on the
merged tree (last column).

What the lanes' evidence is and is not, as each states it:

- D155 and D156 were shown in scratch repositories and by one measurement on
  a lane head. Whether they close a real head is what this wave's closing
  run shows, and the ledger keeps a failed attempt and a stopped call.
- D157 relaxes one thing and says so: a committed receipt is held to the
  step list of the commit it names, not to the list of the tree that reads
  it, because the tiers gained a step.
- D158 reproduces the difference between local and hosted skips as an effect
  of the fetch. It is one receipt commit.
- D159, D161 and D162 are post hoc. They decide, apply and adopt nothing.
- D160 changes no sentence and no figure.
- D163 ran on placeholder codes. No person has a packet.
- D164 found the wave-9 head closed as claimed and one paper sentence wrong.

Found by the integration in lane files, and repaired without touching a
gate (D165): five literals in four lanes' files that `make privacy-gate`
refuses (made-up mailboxes, a made-up rater id, a made-up home path).

## 2. Integration changes that are no lane's

- **Frozen-base record advanced** to the wave-9 head as pushed.
- **The hosted run of the pushed wave-9 head stored** under
  `results/ci/final_head/w9/` (D157's tool; one observation).
- **Wave 9 archived** under `results/ci/w9/`, with that stored run copied
  in; `results/ci/closing_record.py --check --wave w9` re-renders the record
  byte for byte. The open wave is wave 10.
- **`results/ci/closure_runbook.py` compares waves by number.** As text
  `w7` is not before `w10`; the refusal for an unarchived earlier wave could
  not fire for wave 10 and its negative control failed. The control passes
  now, unchanged apart from the name of the open wave.
- **Tests adapted, none loosened**: the scratch-repository tests of the
  runbook and of the wrapper walk the open wave; where two lanes moved the
  same test, both lanes' assertions are kept.
- **Generated files rebuilt on the merged tree**: the lineage report of
  D161 (its count of files read), the owner package of D162 (it hashes its
  script; its rehearsal clone fails the frozen gate after a rehearsal commit
  when the branch it is built on is named as an integrated head, so it was
  built with the local branch under another name for the length of the
  build, as D165 states), the files of D163 that quote the hash of the analysis plan (the
  plan states its entry's number, so its hash moved with the renumbering;
  no verdict exists under either), the skip profile and the skip
  reconciliation after the archive.
- **Rebuilt once here, taken from no lane:** decision-range macro and tag
  statement, both PDFs, the arXiv manifest, then in the D107 order the
  release indexes, the paper preflight, the cross-gzip receipt and the
  offline proof.
- **Conflicts.** `docs/DECISIONS.md` (entries appended in merge order),
  `Makefile` (both lanes' targets kept), `tests/test_closure_fixedpoint.py`
  (both lanes' assertions kept); for the decision-range macro and the tag
  statement no lane's copy was taken.

## 3. Wave-9 verifier report

`ready`, no blocking finding.

| non-blocking item | where it went |
|---|---|
| 1: the wrapper's first real use (a false refusal, unpushed last commits, refusals in no ledger row) | D155, used here |
| 2: one lagging offline-proof row | D156: step 3b of this wave's closing order |
| 3: the hosted run of the pushed wave-9 head not stored | D157 and section 2: stored, reconciled, archived |
| 4: the final-head check in no CI tier | D157 |
| 5: local skips against hosted ones | D158 |
| 6: the guards of the D150 build | D159 |
| 7: the training paragraph's count ungated | D160 |
| 8: open by design | unchanged; D161, D162 and D163 prepare owner choices and make none; see section 5 |

## 4. Validation

Before step 0, on the merged tree: `make lint`, `make privacy-gate`,
`make provenance-gate`, `make frozen-gate` (with the append-only gate), the
check targets of section 1, `make writers-check`, and the test suite once as
a whole. The suite at the closed head is step 4 of D107 (one fresh-clone run
of the full tier on the integration machine, two hosted jobs), and its
result is in the receipts and the ledger, not here.

## 5. Not done

- `prereg-v3` is not pushed by this integration unless
  `make prereg-v3-certificate-gate` exits 0 at the merged tree. It was read
  before step 0 and exited 2, `no_push`: the owner's decision file is not
  on file, and the integration did not write it for the owner. No tag was
  made, moved or pushed.
- Nothing is uploaded to Hugging Face. Nothing was deposited or submitted.
  No pull request was opened.
- No episode was run, no provider was called, no open frontier cell
  advanced.
- No human false-positive verdict exists; the reading of D163 is `no_go`.
- The revenue-field choice is not made; seed 521 is not adopted.
- The D150 table is not in the paper.
- The hosted run of the pushed wave-10 head cannot be stored at that head
  (D157): storing it is a later commit.
- `hillclimb/w7-integrated-malha` on the remote still does not contain its
  own closing record; wave 6 has none.
