# Wave-11 integration report

Branch `hillclimb/w11-integrated-malha`, from `hillclimb/w10-integrated-malha`
at `4a2db80b694dd805957937721182a8b0f09c7719`. Decision entry: D176.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

<!-- closing-outcome:begin -->
## Closing outcome

This report is source: it is committed at step 0 of the D107 order, and a later edit of it restarts the order. The outcome of the wave-11 closing run is therefore not typed here. It is written by `results/ci/closure_fixedpoint.py` to `results/ci/W11_CLOSING_OUTCOME.md`, from the ledger `results/ci/walks/w11.jsonl`: every walk of the order, the walks that failed with their evidence, the pushed-head entry, and the contents the receipts are about. `results/ci/RELEASE_CLOSURE.json` names that file by hash. Whether the head you read is the fixed point is what `make closure-fixedpoint-check CLOSURE_WAVE=w11` prints; if that file is absent or the check fails, the outcome is not recorded and this report claims none.
<!-- closing-outcome:end -->

The presence of `results/ci/W11_CLOSING.md`,
`results/ci/W11_CLOSING_OUTCOME.md` or `results/ci/RELEASE_CLOSURE.md` shows
nothing by itself (D135): the checks are the test. Beside the one named above
they are `make release-order`, `make release-closure-check` and
`make closure-verify CLOSURE_WAVE=w11`. Since this wave the last of them
also asks for three things the wave-10 closing did not have: the skip-profile
check (D166), the tests that can read `results/ci/` run on the closed head
(D167), and a run of the whole suite recorded for exactly HEAD (D168). The
closing record `results/ci/W11_CLOSING.md` names the commit the receipts were
run on and the commit origin held when they were run; this report, being
source, names neither, and it cannot name the head that contains it.

## 1. Lanes

Ten lanes were offered. Ten were merged. None was rejected.

| merge order | lane | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|
| 1 | `skip-profile-final-head-repair` | D166 | POST HOC: the skip-profile rendering no longer lists the receipts of the top-level slot, which the closing order replaces; the check is a gate of `make closure-verify`; the wave-10 failure reproduced and held by a control | `make skip-profile-check`, `tests/test_skip_profile.py` |
| 2 | `slot-receipt-general-guard` | D167 | POST HOC: the tests that can read `results/ci/` are a computed tier; the tier is run on the closed head as a gate; the inference from the receipt commit to the final head tested by replacing the slot in a scratch copy | `make slot-guard-check`, `make slot-tier` inside `make closure-verify`, `tests/test_slot_guard.py` |
| 3 | `final-head-fulltier-evidence-design` | D168 | POST HOC: the test tier of a commit is known only from a run that names that commit; `closure-verify` asks for one at HEAD; the wave-10 pushed head pinned as red; a red pushed head can be archived only as red | `make final-head-tests-check`, `make ci-final-head-check`, `make final-head-tests-gate`, `tests/test_final_head_tests.py` |
| 4 | `closure-stopped-calls-ledger-hardening` | D169 | POST HOC: the closing ledger held to its own history, failed evidence to the bytes its row names, a killed call becomes a row written by the next call | `tests/test_closure_fixedpoint_stopped_calls.py`, `tests/test_closure_fixedpoint.py`; first real use is this wave's closing run |
| 5 | `decision-ordering-metadata-consistency` | D170 | POST HOC: numbers and dates of the decision log as a record; the one date typed ahead of its commit named, no entry edited; a gate on new entries | `make decision-metadata-check`, `make decision-metadata-gate`, `tests/test_decision_metadata.py` |
| 6 | `w6-w7-release-record-reconciliation` | D171 | POST HOC: one ledger, from git, of which wave has a closing record and whether its pushed head holds it; wave 6 keeps none; nothing decided for the owner | `make release-records-check`, `tests/test_release_record_ledger.py` |
| 7 | `fp-blind-adjudication-power-design` | D172 | POST HOC: what the false-positive audit sample can show, computed before any verdict; a blind sheet and an import with controls, run on placeholder codes; no verdict | `make fp-adjudication-design-verify`, `make fp-adjudication-design-check` |
| 8 | `revenue-field-migration-rehearsal` | D173 | POST HOC: each option of the D136 draft committed and taken back in a scratch repository under the frozen gate; nothing applied | `make revenue-field-rehearsal-check`, `tests/test_revenue_field_migration_rehearsal.py` |
| 9 | `seed521-rootcause-owner-rehearsal` | D174 | POST HOC: the lineage of seed 521 as one ledger with a control per link; the owner's step executed in a scratch clone beside a guarded preflight; nothing adopted | `make seed521-rehearsal-check`, `tests/test_v3x_seed521_owner_rehearsal.py` |
| 10 | `adversarial-w10-verifier-residual-audit` | D175 | POST HOC: the wave-10 head read against its verifier's report; B1 kept on record as a failing head; further tests of the rendering; a plan of the final-head tier; the frozen-base record advanced | `tests/test_final_head_tier.py`, `tests/test_skip_profile.py`, `make frozen-gate` |

Every lane appended its entry as D166. They were renumbered in merge order
on preparation commits (D067 rule); lane 1 is unchanged.

Each lane was read for: a diff under a frozen path (none: `git diff
--name-only 4a2db80b6 HEAD` lists nothing under `src/`, `taxonomy.json`,
`CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`), deletions in
`docs/DECISIONS.md` (none; `make append-only-gate`), a moved registered
figure (none: every entry is post hoc and adds artifacts of its own), a
loosened test, and its own check target on the merged tree (last column).

What the lanes' evidence is and is not, as each states it:

- D166, D167, D168 and D169 were shown in scratch repositories and on lane
  heads. Whether they hold a real closed head is what this wave's closing
  run shows; the ledger keeps a failed attempt and a stopped call.
- D168 relaxes one thing and says so: D157 allowed an archive only with a
  green run of the pushed head, and a head pinned as red may now be
  archived, stored as red.
- D170 edits no entry. The date it finds typed ahead of its commit stays.
- D171, D173 and D174 decide, apply and adopt nothing.
- D172 ran on placeholder codes. No person has a sheet.
- D175 is a second reading of the wave-10 head. Its repair of the
  rendering duplicates D166's; the tree holds D166's script and both
  lanes' tests.

Found by the integration in lane files, and repaired without touching a
gate (D176): one made-up mailbox that `make privacy-gate` refuses, one
skip site that `make skip-reconcile-check` refused as undeclared, and three
ref writes of a scratch repository that `make provenance-gate` refused as
undeclared. The last two are declared in the tables those checks read; that
is a longer list of declared places, and D176 says what each is.

## 2. Integration changes that are no lane's

- **The red hosted run of the pushed wave-10 head stored as red** under
  `results/ci/final_head_tests/w10/` (D168's tool; one observation).
- **Wave 10 archived** under `results/ci/w10/`, with that stored run copied
  in; `results/ci/closing_record.py --check --wave w10` re-renders the
  record byte for byte. The open wave is wave 11.
- **Conflicts.** `docs/DECISIONS.md` (entries appended in merge order),
  `Makefile` and `docs/RELEASE_ORDERING.md` (every lane's targets and
  sentences kept), `results/ci/closure_runbook.py` (the three commands
  D166, D167 and D168 add to `VERIFY` all kept, after the earlier gates),
  `scripts/skip_profile.py` and its rendering (D166's taken, D175's copy of
  the same repair not), `tests/test_skip_profile.py` (both lanes' tests
  kept); for the decision-range macro and the tag statement no lane's copy
  was taken.
- **Tests adapted, none loosened**: two assertions about the shape of the
  merged tree (the place of `final-head-tests-gate` in the list, the end of
  one chain of the slot tier), one test of the red-pin table that keeps the
  tree's pins, and the scratch-repository tests that walk the open wave.
  D176 names each.
- **Generated files rebuilt on the merged tree**: the rehearsal of D174 (it
  hashes its script, which states its entry's number; its scratch clone
  fails the frozen gate when the branch it is built on is named as an
  integrated head, so it was built with the local branch under another name
  for the length of the build, as D176 states and as D165 did for D162);
  the files of D171, D172 and D173 rebuilt by their targets; the index, the
  labels and the skip reconciliation after the archive.
- **Rebuilt once here, taken from no lane:** decision-range macro and tag
  statement, the PDFs, the arXiv manifest, then in the D107 order the
  release indexes, the paper preflight, the cross-gzip receipt and the
  offline proof.

## 3. Wave-10 verifier report

`needs-fix`, one blocking finding.

| item | where it went |
|---|---|
| B1 (blocking): the pushed wave-10 head fails two tests of `tests/test_skip_profile.py`; its hosted run is red | D166 (the rendering does not move with the slot; the check gates a closed head), D167 and D168 (the general guards); the wave-10 head itself stays red and is stored as red (section 2). Closed for this head only if the checks named under "Closing outcome" pass at the head you read and its hosted run is green |
| 1 (not blocking): the report did not list the test failures cured before the walk; a package built with the local branch renamed | section 4 of this report lists them; the renamed build recurs for D174 and is stated in D176 and section 2 |
| 2: a hash that moved with the renumbering | no verdict existed; nothing to do. This wave's generated files that state a number are in section 2 |
| 3: no step ran the suite at the final head; a second file under `results/ci/` depended on the slot | D168: `make final-head-tests-run` after the last commit of the order, a gate of `make closure-verify`; D167: the tier that reads `results/ci/`, run on the closed head |
| 4: local skips against hosted ones | unchanged (D158 explains it); the rendering of D158 no longer lists the slot (D166) |
| 5: open by design (owner's choices, the wave-6 and wave-7 records) | unchanged; D171 states the records from git, D172, D173 and D174 prepare the choices and make none; see section 5 |

## 4. Validation

Before step 0, on the merged tree: `make lint`, `make privacy-gate`,
`make provenance-gate`, `make frozen-gate` (with the append-only gate and
the decision-metadata gate), `make arxiv-check` and the check targets of
section 1, each exiting 0. The test files of the closing tools, the skip
profile, the slot guard and the final-head tools were run as files. The
suite as a whole was started once before step 0 and stopped by the
integrator a little over a third of the way through, on a machine shared
with other runs; up to there three tests had failed, the three that fail on
any tree before its walk (listed last below). `make writers-check` was not
run separately before step 0. So the suite as a whole, and the writers
check where a tier holds it, are shown for this source only by step 4 of
D107 (one fresh-clone run of the full tier on the integration machine, two
hosted jobs), whose result is in the receipts and the ledger, not here.
The suite at the final head is the run of D168, a row in the git directory
of the clone that made it, and the hosted run of the pushed head.

Failures met on the merged tree before the walk, and what cured each (the
wave-10 verifier asked for this list):

- `tests/test_slot_guard.py`, one test: it asserted that the chain from
  `tests/test_skip_profile.py` to `results/ci/` ends in the script; with
  D166 merged the test file names the directory itself. The assertion
  accepts either end.
- `tests/test_final_head_tests.py`, one test: it matched
  `final-head-tests-gate` as the closing entry of `VERIFY`; with D167
  merged `slot-tier` follows it. It is matched as an entry.
- `tests/test_final_head_tests.py`, one test, after the archive of wave 10:
  it replaced the red-pin table by a made-up wave alone, and the archived
  wave 10 then had no pin. It keeps the tree's pins beside the made-up one.
- The scratch-repository tests of `tests/test_closure_runbook.py`,
  `tests/test_closure_fixedpoint.py` and
  `tests/test_closure_fixedpoint_refusals.py` name the open wave, which is
  wave 11 after the archive.
- `make privacy-gate`: a made-up mailbox in
  `tests/test_final_head_tests.py`, written as string pieces.
- `make skip-reconcile-check`: the skip site of
  `tests/test_release_record_ledger.py`, declared under an existing cause.
- `make seed521-rehearsal-check`: the script's hash moved with the
  renumbering; rebuilt (section 2).
- `make provenance-gate`: the decision-range macro and the tag statement,
  rebuilt after D176 was appended.
- `make provenance-gate`: three ref writes in the scratch repository of
  `scripts/revenue_field_migration_rehearsal.py` (D173), declared; the
  `prereg-v3` execution pack and certificate, which hash the script that
  holds the declarations, rebuilt (verdict unchanged, `no_push`).
- Not cured, because the walk cures them: one test of
  `tests/test_closing_record_pushed_head.py` (an open wave has no
  pushed-head entry until the step that writes it) and two of
  `tests/test_paper_preflight.py` (the preflight report is a layer of the
  order, rebuilt at its step).

## 5. Not done

- `prereg-v3` is not pushed by this integration unless
  `make prereg-v3-certificate-gate` exits 0 at the merged tree. It was read
  before step 0 and exited 2, `no_push`: the owner's decision file is not
  on file, and the integration did not write it for the owner. This clone
  holds no tag of that name. No tag was made, moved or pushed.
- Nothing is uploaded to Hugging Face. Nothing was deposited or submitted.
  No pull request was opened.
- No episode was run, no provider was called, no open frontier cell
  advanced.
- No human false-positive verdict exists.
- The revenue-field choice is not made; seed 521 is not adopted.
- The hosted run of the pushed wave-11 head cannot be stored at that head:
  storing it, and pinning the head as green or red, is a later commit.
- `hillclimb/w7-integrated-malha` on the remote still does not contain its
  own closing record; wave 6 has none.
