# Wave-12 integration report

Branch `hillclimb/w12-integrated-malha`, from `hillclimb/w11-integrated-malha`
at `bdb6ac6ef`. Decision entry: D186. Dated 2026-12-03.

No count of tests is typed here. Counts are in the receipts under
`results/ci/`.

## Closing outcome

This report is source: it is committed before the D107 order is walked, and a
later edit of it restarts the order. The outcome of the closing run is
therefore not typed here. The run is the closing run of wave 11, walked on
this branch (section 3): its outcome is written by
`results/ci/closure_fixedpoint.py` to `results/ci/W11_CLOSING_OUTCOME.md`
from the ledger `results/ci/walks/w11.jsonl`, and the stanza the wrapper
checks is the one in `docs/W11_INTEGRATION_REPORT.md`, unchanged. Whether the
head you read is the fixed point is what
`make closure-fixedpoint-check CLOSURE_WAVE=w11` prints; beside it,
`make closure-verify CLOSURE_WAVE=w11`. If the outcome file is absent or a
check fails, the outcome is not recorded and this report claims none. This
report cannot name the head that contains it.

## 1. Lanes

Ten lanes were offered. Nine were merged. One was held back.

| merge order | lane | lane head | entry | what it adds | checked on the merged tree by |
|---|---|---|---|---|---|
| 1 | `closure-resume-negative-controls` | `ce0ec162e` | D177 | POST HOC: a walk resumed after a call killed inside `local_receipt` names and keeps the bytes the dead call left in the slot; the file of a call killed in another clone is carried (`--found-journal`); a slot file or a test-run row cut short is refused by name | `tests/test_closure_fixedpoint_resume.py`, `tests/test_final_head_tests.py`; first real use is this closing run |
| 2 | `final-head-evidence-atomicity` | `13e1d5d15` | D178 | POST HOC: the commits after the receipts' run commit may change only the wave's closing writes; a gate of `make closure-verify`; the archived waves read from git, wave 5 recorded as not atomic | `make evidence-atomicity-check`, `make evidence-atomicity-gate` inside `closure-verify`, `tests/test_evidence_atomicity.py` |
| 3 | `adversarial-w11-closure-release-audit` | `e06cd2ac0` | D179 | POST HOC: the pushed wave-11 head read against what the integration said of it; the head recorded as not closed; its green hosted run stored; a byte copy of the killed call's file | `make w11-adversarial-audit-check`, `tests/test_w11_adversarial_audit.py` |
| 4 | `prereg-v3-owner-execution-packet` | `b48ec992f` | D180 | POST HOC: one packet for the owner with the commands in order and what each refuses; verdict `no_push`; nothing signed, tagged or pushed | `make prereg-v3-packet-check` (inside `make provenance-gate`), `make prereg-v3-packet-gate`, `tests/test_prereg_v3_owner_packet.py` |
| 5 | `fp-blind-adjudication-execution-rehearsal` | `81a1e3ab6` | D181 | POST HOC: the blind adjudication walked forward and taken back on placeholder codes with a copy after every step; no human verdict | `make fp-adjudication-rehearsal-verify`, `tests/test_v22_fp_adjudication_rehearsal.py` |
| 6 | `seed521-rootcause-remediation-prototype` | `81e627c93` | D182 | POST HOC: each cause of the seed-521 failure gets a candidate correction, built in memory outside `src/` and measured; none is an honest retroactive fix; the negative result stands; nothing adopted | `make seed521-remediation-check`, `make seed521-remediation-build-check`, `tests/test_v3x_seed521_remediation.py` |
| 7 | `h5-semantic-decomposition-deepening` | `6e8ddb6d1` | D183 | POST HOC: the date repair of D150 crossed with a semantic reference level, from committed rows; each sentence about H5 gets a computed status; no registered verdict moves | `make h5-interaction-check`, `tests/test_posthoc_h5_interaction.py` |
| 8 | `hf-package-publication-readiness` | `d38a7a6d6` | D184 | POST HOC: whether the dataset viewer config loads, checked offline; one caveat recorded as open; nothing uploaded | `make hf-viewer-loadability-check`, `make hf-readiness`, `tests/test_hf_viewer_loadability.py` |
| 9 | `paper-claim-readability-audit` | `c5156910f` | D185 | POST HOC: README, blog and paper source read for overclaim, status wording and provenance; passages qualified, captions name their status, the November drafts carry a superseded notice; one script holds the rules to the committed files; no registered reading or number changes | `make claim-readability-check`, `make training-claim-check`, `tests/test_claim_readability_audit.py` |

Held back: `revenue-field-migration-decision-close` (`05f7c31ff`). The lane
reports itself as partial. It holds a script whose build was never run to
its end and a draft patch to `scripts/frozen_base.py`; it has no report, no
test, no target and no decision entry, and the script names an entry that
does not exist. It claims no number. A draft change to a gate with nothing
run behind it is not merged. The branch is on the remote as the lane left it.

Every lane that wrote an entry numbered it D177. They were renumbered in
merge order on preparation commits (D067 rule); lane 1 is unchanged.

Each lane was read for: a diff under a frozen path (none: `git diff
--name-only bdb6ac6ef HEAD` lists nothing under `src/`, `taxonomy.json`,
`CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`; `make frozen-gate`),
deletions in `docs/DECISIONS.md` (none; the append-only gate), a moved
registered figure (none: every entry is post hoc and adds artifacts of its
own), a loosened test or gate (none: the edits to
`results/ci/final_head_tests.py`, `results/ci/closure_fixedpoint.py` and
`results/ci/closure_runbook.py` add refusals), and its own check target on
the merged tree (last column).

What the lanes' evidence is and is not, as each states it:

- D177 and D178 were shown in scratch repositories only. Whether they hold
  a real head is what this closing run shows.
- D179 says the pushed wave-11 head is not closed. Nothing here changes
  that: that head has no receipts and gets none.
- D180 gives the owner a packet. Its gate exits non-zero by design while no
  owner decision is on file.
- D181 ran on placeholder codes. No person has a sheet and no
  false-positive verdict exists.
- D182 finds no candidate that is an honest retroactive fix. Seed 521 is
  not adopted.
- D183 is post hoc; it moves no registered verdict.
- D184's gate `hf-viewer-loadability-gate` exits non-zero while its caveat
  is open; it is deliberately not part of `make validate`.
- D185 rewords; the PDFs and the arXiv manifest were stale on the lane head
  and are rebuilt here. Its notices on the November drafts also moved three
  files the unpushed `prereg-v3` tag holds (section 4).

## 2. Integration changes that are no lane's

- **`results/ci/closing_record.py`: `CLOSING_BRANCH`.** A table from an open
  wave to the branch its order is walked on, with one row (wave 11, this
  branch). `closure_runbook.branch_of`, the wave the wrapper and the runbook
  infer from the checked-out branch, and `evidence_atomicity.branch_of` read
  it. The closing record gains a sentence saying the order was not finished
  on the wave-11 branch. One test names the branch through the runbook
  instead of typing it. No refusal was removed.
- **Rebuilt once, taken from no lane:** the decision-range macro and tag
  statement (`scripts/provenance_consistency.py build`), `paper/malha.pdf`
  and `paper/malha_v22_draft.pdf` (pdfLaTeX, the build of
  `scripts/paper_preflight.py`), `paper/arxiv/MANIFEST.json`
  (`make arxiv-package`), `results/audit/claim_readability/claim_readability.json`
  (its script states its entry's number).
- **The `prereg-v3` closure exported again** (section 4), and after it, in
  order, the owner's package, the execution pack, the certificate and the
  packet. The tag object, the push verdict and the certificate's verdict
  are unchanged.
- **Checked and found current, not rebuilt:** the release-record ledger;
  the lane records of D179, D181, D182, D183 and D184.
- **D186** and this report.

## 3. The wave-11 verifier report and the closing run

The verifier's verdict on wave 11 was `needs-fix`, with one blocking
finding.

| finding | what was done |
|---|---|
| B1: the pushed head `bdb6ac6ef` is not closed; the D107 order stopped inside `local_receipt` with no source change needed to resume | The wave-12 lanes are source, so the first walk cannot be resumed over the merged tree. The order is walked again from its first step as walk 2 of `results/ci/walks/w11.jsonl`, on this branch. Walk 1's rows stay. The killed call is entered as a carried row from the file it left in the wave-11 integrator's clone. The pushed wave-11 head itself stays unclosed, and D179 records it so. |
| non-blocking: the wave-11 integrator's result predated the green hosted run of `bdb6ac6ef` | D179 stores that run. It is the run of an unclosed head. |
| non-blocking: lane heads red on the hosted workflow for integration-time reasons | Not repaired on lane branches; the merged tree is what is validated. |
| non-blocking: owner items open by design | Unchanged (section 5). |

The order, with what each step is held to, is in
`docs/CLOSURE_FIXEDPOINT_RUNBOOK.md`. Receipts of walk 1 do not exist, and
no receipt about other contents is reused: the receipts of this run are made
on the merged tree, by a fresh clone locally and by the hosted workflow of
the pushed commit. A failed step or a stopped call of this run is a row of
the ledger and is rendered into the outcome file.

After the last commit of the order: `make final-head-tests-run` or
`make final-head-tests-observe` at exactly that commit, then
`make closure-verify CLOSURE_WAVE=w11`. Their rows are in the git directory
of the clone that made them (D168); a tracked copy of the hosted run of the
last commit can only be stored by a later commit.

## 4. Found by the integration in lane files

One thing, found by `tests/test_prereg_v3_closure.py` on the merged tree.

D185 puts a superseded notice at the top of three November drafts
(`docs/ARTICLE.md`, `docs/article/malha.tex`, `docs/article/malha-paper.md`).
The commits of the unpushed `prereg-v3` tag hold the earlier bytes of those
three files, and `results/provenance/prereg_v3_closure.json` resolved them
from this tree at the same path. After the notices the tree no longer holds
those bytes. With git the closure still resolved them from the object store,
so `make provenance-gate` passed; without git, which is the case of an
extracted archive, three more files were unresolved than the closure states,
and the test of that case failed. The lane did not run that test.

Repaired without touching the test, the script or the notices: the tag was
reconstructed in a scratch repository from the closure
(`scripts/prereg_v3_closure.py reconstruct`; `git fsck --strict` ok, the
same tag object), and the closure exported again from it
(`export --write`). The three earlier files are now embedded under
`results/provenance/prereg_v3_closure_blobs/`, each filed under its
identifier; the generated sentence of `docs/PREREG_V3_TAG_RUNBOOK.md`
follows. No tag was created in this clone, none pushed. The push verdict
of the closure is what it was.

A second thing, found by the closing order itself (walk 2, step
`preflight`; the failure is a row of the ledger). The longer captions of
D185 left three consecutive tables of the v2 results section alone on a
page, and pdfLaTeX warned that a text page holds only floats;
`make paper-preflight` refuses a log with a warning. The three tables now
allow a float page (`[!htbp]` where they had `[!htb]`); no word, number,
caption or order of the paper changes. Both PDFs and the arXiv manifest
were rebuilt, and the order restarted as a new walk. D187 records it. The
preflight check is unchanged.

A third and a fourth, found by walk 3 (D188). The hosted run of the head
that walk pushed, `f685f28c0` (run 47075855393), is red on two tests, which
fail in this clone at that commit too. One is a test of D177 that asserted
no row of the wave-11 ledger says `carried`; the first real carried row is
in that ledger now. The test holds the rows of before wave 12 as it did and
holds a later carried row to being that one call. The other is the reader
list of D124, which lacked the script of D182; the record and the three
records that follow it were rebuilt by their targets, the test unchanged.
The local receipt call of walk 3 ended with status 143 because the
integrator stopped it once the hosted run of the same commit was red; it
had not reached the tests, it is not a harness limit and not a verdict, and
it is a stopped-call row of the ledger. The hosted runs of the commits
pushed earlier on this branch were cancelled by the next push; none is a
verdict. `f685f28c0` is a red head and is not closed.

D188 names three records rebuilt after the reader list. There is a fourth:
the migration rehearsal of D173 reads the package and the lineage, and was
rebuilt after them by its own target, in its own commit; its difference is
the count of readers the draft does not route.

A fifth, found by walk 4 (D189). The head that walk pushed, `a2f4b6387`,
is red on one test in the fresh clone at the full tier and in both jobs of
its hosted run (47091381012); every other step of the local tier passed.
The seed-521 lineage of D152 records the hash of the reader list D188
rebuilt and was not rebuilt after it. The lineage was rebuilt by its
target, and after it the two records that hash it, the owner's package of
D162 and the rehearsal of D174; only hashes and the messages that quote
them move. The failed receipt is committed as failed evidence under
`results/ci/walks/w11/walk-4/`, not as a receipt. `a2f4b6387` is a red head
and is not closed; the order is walked again as walk 5.

Otherwise nothing: the gates named in section 6 passed on the merged tree
with no declared-site list grown, no allowlist entry added and no test
edited beyond the one named in section 2. Anything found after the commit
that last changes this report, in the fresh clone or on the hosted workflow,
is a row of the closing ledger and a later commit, and restarts the order if
it touches source.

## 5. `prereg-v3` and the owner's items

`make prereg-v3-certificate-gate` and `make prereg-v3-packet-gate` were read
at the merged tree. Both exit non-zero with verdict `no_push`
(`awaiting_owner_decision`), the first blocking condition printed being
`authorisation.preflight_is_not_older_than_the_decision`. No tag was made,
moved or pushed; no owner decision was written.

Open and unchanged: the revenue-field choice; seed 521; a human
false-positive verdict; the Hugging Face upload and its viewer caveat; the
arXiv submission.

## 6. Validation

Run on the merged tree before the closing order, each to exit status zero
unless said: `make lint`; `make privacy-gate`; `make provenance-gate`;
`make frozen-gate`; `make slot-guard-check`; `make skip-reconcile-check`;
`make skip-profile-check`; `make release-records-check`;
`make final-head-tests-check`; `make ci-final-head-check`;
`make ci-archive-check`; `make evidence-atomicity-check`;
`make w11-adversarial-audit-check`; `make claim-readability-check`;
`make training-claim-check`; `make fp-adjudication-rehearsal-verify`;
`make hf-readiness`; `make seed521-remediation-build-check`;
`make h5-interaction-check`; `make hf-viewer-loadability-check`; the
`check` of each `prereg-v3` record; `make arxiv-package`. The test files of
the closing tools and of the nine lanes were run in this clone.

The whole suite and `make writers-check` are not run separately: they are
step 4 of the order (a fresh clone at the full tier, and both hosted jobs),
and the run of the whole suite at the last commit follows it. Their results
are the receipts and the ledger, not this paragraph.

## 7. Not done

Nothing is on Hugging Face. Nothing was submitted to arXiv and no pull
request was opened. `prereg-v3` is not tagged. No agent episode was run and
none rescored. `hillclimb/w11-integrated-malha` was not pushed to. The lane
branches were not changed. The held-back lane was not completed here.
