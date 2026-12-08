# malha wave-23 integration — independent verifier report

## Verdict: needs-fix

**Not ready.** The branch, merge topology, frozen-file compliance, privacy posture, generated-artifact fixed points and scientific boundaries are real, and most of the integration report is accurate. But the exact hosted validation of the pushed head has now terminated **failure**, and the failure is not environmental or a transient runner problem. Both hosted tiers fail the same two logical tests at exact head `811a912bd6594648034bf5be738e4c2973ff6bb4`, and I reproduced both failures locally in a fresh verifier clone:

1. `tests/test_final_head_transport.py::test_the_committed_pin_scope_and_red_final_head_rows_hold`
2. `tests/test_lane_closedwave_debt.py::test_the_record_proves_non_applicability_without_turning_it_into_experiment_evidence`

These are integration defects in accepted wave-23 work, not pre-existing red evidence being preserved. The first is a stale generated closure-scope artifact after D307 added a transport pin. The second is an unreconciled design/test contradiction after D313 moved `revenue-field-cascade-check` from worker-only closed-wave debt into suite coverage.

The integration report did not conceal the absence of broad validation: it said exact validation was pending and the hosted run was not yet evidence. That disclosure was honest. The subsequently harvested evidence is nevertheless red, so the integration cannot be accepted as ready.

## Scope, clone hygiene and harvesting

`<normalized-home>/repos/w23-shared-work/malha-verifier` did not exist before this verification. I created a fresh clone of `hillclimb/w23-integrated-malha` there, made no tracked edit, commit, push, tag, pull request, upload, arXiv action, owner decision or adjudication, and finished with the worktree clean at `811a912bd6594648034bf5be738e4c2973ff6bb4`.

There were no interrupted malha-verifier logs or processes in that directory to harvest. `/tmp/w23-verifier-checks` existed but is vernier evidence, not malha; I did not use it. I did harvest the malha integrator's `/tmp/final-gates.{sh,log}` and focused pytest output logs into the verifier clone's `.git/verifier-logs/`. Before broad work I found unrelated contabench validation running on the shared VM; I serialized my own heavier checks and did not start a local full 3,140-test suite because the exact hosted validation was already running. I harvested that hosted run after it reached terminal state instead.

Verifier logs are under `<normalized-home>/repos/w23-shared-work/malha-verifier/.git/verifier-logs/`; scratch worlds are under `.git/verifier-scratch/`. None is tracked.

## Branch, base, lanes and frozen compliance

Independently recomputed:

- `git ls-remote origin refs/heads/hillclimb/w23-integrated-malha` equals local `HEAD`: `811a912bd6594648034bf5be738e4c2973ff6bb4`.
- The remote wave-22 head remains `76a3876505b24e3b76c41c9696735d62ab21eb9f`; the merge base is exactly that commit.
- The wave-23 range has **28 commits**, **10 merge commits**, and **139 files changed, 15,442 insertions, 807 deletions**. These match the integration report.
- Exactly ten remote worker heads matching the supplied lane names exist. Every one is an ancestor of the integration head and is the second parent of the corresponding merge commit.
- Every range author and committer is `Caio Theodoro <[email-redacted]>`; I found no AI-attribution trailer.
- Intermediate preservation commit `16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9` is an ancestor of the final head; the final three commits descend from it.
- `docs/DECISIONS.md` has **977 insertions and zero deletions**. New headings are D304-D314.
- The aggregate diff is empty under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION.md`, `PRE-REGISTRATION-V2.md`, `PRE-REGISTRATION-V3.md`, `results/v2/` and `results/v22/`.
- `results/provenance/frozen_bases.json` only appends the wave-22 base record; it does not remove or rewrite an earlier base.

My fresh `make frozen-gate` run passed against 23 bases and 14 frozen/sealed paths. Append-only and decision-metadata gates also passed: 28 commits descending from wave 22, 11 new headings, 316 decision entries.

## Exact final-head validation: terminal hosted red evidence

Hosted run `47789911563` is now terminal:

- run status `completed`, conclusion **failure**, head branch `hillclimb/w23-integrated-malha`, head SHA exactly `811a912bd6594648034bf5be738e4c2973ff6bb4`, updated `2026-12-07T10:04:51Z`;
- `fresh-clone-tex`: completed failure at `2026-12-07T09:56:37Z`;
- `fresh-clone`: completed failure at `2026-12-07T10:04:50Z`.

I downloaded both uploaded validation receipts after terminal completion:

- full-tier artifact `validation-receipt-full-811a912bd6594648034bf5be738e4c2973ff6bb4`; receipt SHA-256 `9000318fb6ff46a01d4e4c682c6bb23acd89f542ba3c65445308d3c1d2781206`;
- extended-tier artifact `validation-receipt-811a912bd6594648034bf5be738e4c2973ff6bb4`; receipt SHA-256 `8f7744845816101715da3db77fa298788dac91bf43fd0d4192fff4be937d2639`.

Both receipts name the exact pushed commit and content tree hash `186ffeaa17004aec1a218563c40d12c5fbc212f50581cfe6fd6388e523614349`, with clean trees before and after. In both, every non-test step passed, including lint, privacy, provenance, frozen gate, `repro_v22`, pool sample, export, realism, missing-cells, final-head and lane-tier checks. The full tier also passed `arxiv_check` and `paper_preflight_check`. The failing step is the pytest step in both tiers.

Full TeX tier:

- 3,140 tests collected;
- **3,138 passed, 2 failed, 0 skipped**;
- all 14 non-test steps passed.

Extended tier:

- 3,140 tests collected;
- **3,136 passed, 2 failed, 2 skipped**;
- the two skips are only the known `pdftotext`-dependent H5 PDF tests on the non-TeX runner.

The same two tests fail in both tiers. I reran exactly those two tests locally in the verifier clone: **2 failed in 4.99 seconds**. This is exact-head logical-test evidence, hosted and locally reproduced.

## Blocking defect 1: stale generated final-head transport scope

D307 / worker commit `fa4715fddfeb349add678dde582288ced3495c95` added `results/ci/final_head_transport/observations/0bd8fb03f46aabee.json`, a new pinned transport observation. The generated scope file `results/ci/final_head_transport/CLOSURE_SCOPE.md` was not regenerated. Its pinned-observation table still ends at the two older rows (`results/ci/final_head_transport/CLOSURE_SCOPE.md:24-30`).

The owning test requires the committed scope file to equal the rendering of all pinned observations (`tests/test_final_head_transport.py:183`). Recomputing the rendering in memory produces exactly one missing row:

```text
| `0bd8fb03f46aabee.json` | `2026-12-07T06:09:28Z` | 3 | 0 | 1 | 3 | 3 |
```

So the repair is not to delete the pin or hide it; it is to regenerate `CLOSURE_SCOPE.md` with the owning program and commit the generated consequence, then rerun validation. This is a generated-artifact cascade omission in the accepted D307 checkpoint.

## Blocking defect 2: D313 contradicts the closed-wave debt test

D313 lawfully argues that `revenue-field-cascade-check` is now suite-covered rather than worker-only closed-wave debt (`docs/DECISIONS.md:23300-23303`). The live lane table indeed classifies it as `SUITE` (`scripts/lane_check_tier.py:410`).

But `tests/test_lane_closedwave_debt.py:44-55` still iterates over both `slot-handover-rehearsal-check` and `revenue-field-cascade-check` and asserts that each remains `WORKER` with `wanted == CLOSED`, plus an `AWAITING_CLOSED_EXPERIMENT` worker justification. That assertion now fails with `suite != worker_only`.

This is not just a cosmetic stale-text issue. Either:

- the test and perhaps the pinned-record reading must be updated to distinguish the still-worker-only `slot-handover-rehearsal-check` from the now-suite-covered `revenue-field-cascade-check`, with negative controls against false promotion preserved; or
- D313's reclassification is wrong and must be reverted or narrowed.

I do not choose the repair. The current tree cannot have both the D313 placement and the unmodified test. Worker commit `27addce7e6397d1dad7564801aa9b3d4cd353f41` introduced the lane-table change; no wave-23 commit touched `tests/test_lane_closedwave_debt.py`.

## Gates and reproducibility checks independently rerun

Unless otherwise stated, each of the following exited 0 in the fresh verifier clone:

- `make frozen-gate`
- `make privacy-gate` — 7,890 files, zero findings
- `make lint`
- `make provenance-gate` — provenance consistency zero problems; prereg-v3 owner surfaces remain `no_push` / awaiting owner decision
- `uv run python scripts/lane_check_tier.py --check` — 161 targets: 40 receipt, 9 closed-head, 1 existing gate, 16 suite, 95 worker-only
- `uv run python results/ci/release_ci_openlayer_model.py check`
- `uv run python results/ci/receipt_index.py --check`
- `make final-head-tests-check` — historical red rows for waves 10, 17, 18, 20 and 21 remain stored and disclosed
- `make final-head-export-tracking-check` — wave 16 is `CLOSED_AS_NON_EVIDENCE`, exact-head local evidence still absent
- `REQUIRE_LOCAL=1 make final-head-export-tracking-check` — exited 2 as required; the non-evidence closure does **not** satisfy the local-row requirement
- `make skip-reconcile-check`
- `make w19-ready-verifier-audit-check`
- `uv run python scripts/w21_verifier_integration_audit.py check`
- `uv run python scripts/revenue_field_cascade_fixedpoint.py check` — zero problems
- `uv run python scripts/arxiv_manifest_fixedpoint.py check`
- `make paper-preflight-check` — 55 pass, 0 fail, 11 non-gating observations
- `uv run python scripts/hf_builder_cascade.py check`
- `make hf-cross-gzip-check`
- `make hf-offline-proof-check`
- `make hf-readiness` — 17 holds, zero lagging/stale/failing/not-checked; nothing built, contacted or uploaded
- `uv run python scripts/publication_evidence_package.py check --current`
- `make owner-decision-dossier-check`
- `uv run python scripts/owner_external_evidence_deepening.py --check`
- `uv run python scripts/release_exact_finalhead_alignment.py check`
- `uv run python scripts/w17_candidate_push_endgame.py check`
- `uv run python scripts/w17_closure_resume_admission.py check`
- reproduction matrix/readiness checks for w16/w17/w20/w21/w22 through their owning scripts
- `uv run python scripts/hosted_container_dispatch_intake.py check`
- `uv run python scripts/thirdparty_execution_proof.py check`
- `uv run python scripts/thirdparty_w21_readiness.py check`
- `uv run python scripts/posthoc_h5_measurement_depth.py --check`
- `uv run python scripts/lane_closedwave_readiness.py check`
- `uv run python scripts/lane_closedwave_activation.py check`

Additional generated-number and wording gates all exited 0:

- `make training-claim-check` — 30/30 count spans current;
- `make claim-readability-check` — 8 rules hold;
- `make release-order-check`;
- `make release-records-check`;
- `make h5-first-read-wording-check`;
- `make h5-wording-qualification-check` — 26 listed sentences in 5 files.

`uv run python scripts/release_ordering.py status` exits 1 as expected and reports **OPEN**: index, preflight, cross-gzip and offline-proof hold; CI does not because the active receipt slots still contain the preserved stale/moved wave-16 bytes. The live open-layer probe reports exact-head evidence absent locally, `transfer_active_slot` unlawful/false, and wave-17 resumption blocked by `wave17_branch_at_fixedpoint_candidate`.

Artifact reproducibility checks:

- `make arxiv-check` exited 0: 60 files, package SHA-256 `bb8de1587af34fa755b348cc75f14922c3dd292f55191567f0b83e6d57fda40c`, 61 pages under pdfLaTeX and 61 under tectonic.
- Two independent `uv run malha generate --seed 42` trees were byte-identical under `diff -qr` (238 files each, same world hash); `uv run malha verify` on one exited 0 with zero findings.

Focused tests:

- every wave-23-changed test file together: **192 passed, 0 failed**;
- `tests/test_lane_check_tier.py`: **25 passed**;
- the inferred integration owner/revenue/arXiv/paper selection (`test_owner_decision_execution_dossier`, `test_owner_external_evidence_deepening`, `test_owner_operator_evidence_packet`, `test_revenue_field_cascade_fixedpoint`, `test_revenue_field_execution_deepening`, `test_arxiv_manifest_fixedpoint`, `test_paper_preflight`): **79 passed**.

I also harvested the integrator's focused logs. They show 98 dots, 25 dots and 79 dots respectively, but not the exact command lines; my independent 192-test changed-file run is broader than the claimed merged-lane selection and my 79-test selection exactly reproduces the second claimed count.

## Independent arithmetic and evidence spot checks

The H5 measurement-depth artifact is not merely self-consistent generated prose. I independently recomputed its fixed-count reference from the sealed wave-22 rows:

- class combination counts 105, 1,365 and 15 multiply to 2,149,875;
- fixed-count reference mean 45,690.856 BRL;
- observed exposure 37,575.05 BRL;
- tail counts 635,249 / 1,514,627 / 1 / 1,193,879 all match the artifact exactly;
- the partition sum is exactly 2,149,875.

For the wave-22 full-pool container evidence, I did not rerun the completed 270-world heavy measurement. I inspected the still-present Docker image `sha256:0fc8dbfbc468...`; its labels exactly name commit `76a3876505b24e3b76c41c9696735d62ab21eb9f`, tree `8115184978051afcb493f7ac2549ba4b60d98297`, and the same Dockerfile/lock SHA-256 values I recomputed from the wave-22 git object. The binding's receipt hash matches the committed receipt bytes. This corroborates the evidence chain, but the run remains self-reported one-machine local evidence exactly as disclosed.

I independently queried current GitHub workflow intake: only `.github/workflows/repro.yml` is registered/active; `repro-pool-container.yml` and the other manual-container names are 404. This corroborates the D311 pinned intake observation as of verification time, without making it execution evidence.

## Wave-22 numbered nonblocking findings: honestly addressed or intentionally preserved

| # | wave-22 finding | wave-23 state independently verified | reading |
|---|---|---|---|
| 1 | Release ordering remains OPEN | Still OPEN. Pre-CI layers hold; CI fails on the same preserved stale/moved wave-16 slot bytes. D305 strengthens exact-scope, five-axis credit and non-transfer semantics. | intentionally preserved; machinery improved |
| 2 | Wave 17 remains open | Still open. Remote wave 17 remains red head `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`; admission remains `blocked_before_first_candidate_push`. D304 sharpens non-substitution. | intentionally preserved; evidence deepened |
| 3 | Container reproduction debt substantial | Materially deepened but not closed: exact wave-22 local full-pool 270/270 evidence exists with network `none`; hosted, third-party, other-machine and later-head evidence remain absent. D311/D312 are readiness/contracts, not execution. | real bounded progress; core debt preserved |
| 4 | Lane aggregation incomplete | Improved in classification: 95 worker-only rows, but only 5 are checks, 4 covered-strong and 1 awaiting lawful experiment. However the D313 reclassification introduced blocking failure 2. | real partial improvement, defectively integrated |
| 5 | Original wave-16 exact-head local row absent | D307 closes the recovery question as unrecoverable non-evidence without backfill; exact-head local evidence remains absent and `REQUIRE_LOCAL=1` still refuses. But the lane omitted the transport-scope regeneration causing blocking failure 1. | honest negative closure, defectively cascaded |
| 6 | Owner decisions open | Still open. D309 adds executable blind workflow machinery; no human label, adjudication, attestation or owner decision exists. | intentionally preserved; machinery improved |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true. D314 states this explicitly. | honestly bounded |
| 8 | Release artifacts name an ancestor source commit | Still a boundary. Wave-23 source commit `ff47424db0b703f8fad47f864426ba9cdaf36010` is an ancestor of HEAD; D308 clarifies the wave-22 source/final-head relation but creates no exact-final-head publication evidence. | clarified; remains a boundary |
| 9 | Prior verifier single-branch provenance limitation | The fresh verifier clone had the public refs needed; provenance gate passed with zero problems. This was a verification-process limitation rather than tree debt. | verification coverage improved |
| 10 | No broad local green receipt after repair | For wave 23 the answer is now stronger and negative: exact hosted validation is complete and red. I did not run a duplicative local full suite. | not preserved as absence; now blocking red evidence |
| 11 | Provenance gate disclosed unresolved public object locators | I did not observe that residual in this fresh clone: the provenance gate reports zero problems and resolved object counts. The wave-23 integration report's mapping table omits this eleventh numbered finding rather than saying so. | apparently addressed/obsolete; minor reporting omission |

## Are the ten accepted checkpoints real improvements?

Mostly yes within their disclosed evidence-engineering scope, but two are defectively incomplete:

1. **D304 wave-17 endgame:** real negative reobservation and non-substitution sharpening; closes nothing.
2. **D305 release-CI open-layer repair:** real semantic improvement separating exact-head evidence from slot credit and wave-17 tail evidence.
3. **D306 H5 measurement depth:** real post-hoc machine-only analysis; independently spot-recomputed arithmetic matches. It moves no registered reading.
4. **D307 wave-16 local-row recovery:** honest negative provenance closure without backfill, but it failed to regenerate `CLOSURE_SCOPE.md`; this is blocking defect 1.
5. **D308 exact-final-head alignment:** real clarification of ancestor-source alignment versus byte-exact publication evidence; no upload or validation claim.
6. **D309 blind FP workflow:** real executable pre-label machinery. It fabricates no labels and starts no review; it is not scientific adjudication evidence.
7. **D310 wave-22 full-pool container evidence:** substantive bounded reproduction evidence, tightly scoped and corroborated by image/binding inspection, but self-reported one-machine local evidence by design.
8. **D311 hosted intake:** real pinned negative intake evidence, corroborated by my current read-only API check; it is readiness only.
9. **D312 third-party proof contract:** real machinery and synthetic rehearsal boundaries; no third-party execution or attestation exists.
10. **D313 lane aggregation reduction:** real strengthened suite coverage/classification in part, but it failed to reconcile the closed-wave debt test; this is blocking defect 2.

Thus the checkpoints overlap and are mostly evidence infrastructure/post-hoc analysis. They are not ten independent scientific measurements.

## Secrets, privacy and owner-action hygiene

`make privacy-gate` passed over 7,890 files with zero findings. My independent scan of every added diff line for common GitHub/OpenAI/Hugging Face/AWS token shapes, bearer literals, private-key blocks, `docs/private` references and AI-attribution strings found no hits. `git ls-files 'docs/private*'` is empty.

Remote state independently observed:

- zero open GitHub pull requests;
- tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`;
- the only GitHub release object remains the pre-existing draft for `v2.1-corrected-artifacts`;
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remains at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`.

I found no upload, credential use, owner decision, human adjudication, release action or arXiv submission.

## Generated-number discipline and scientific framing

README did not change in the wave-23 range. Registered/sealed inputs did not move. Paper prose source did not change; the paper-visible source change is the generated provenance macro moving D303 to D314, with regenerated PDFs. The H5 artifact labels itself post hoc/exploratory and carries explicit forbidden/contradicted claim boundaries. The blind workflow fabricates no labels. The publication/HF artifacts say upload and owner decision are false. Release ordering is openly OPEN.

I found no scientific overclaim. The validation failure is operational/generated-artifact consistency, not evidence of scientific misconduct.

## Integration-report accuracy

The integration report is largely accurate. In particular, its branch topology, aggregate diff statistics, frozen diff, decision counts, remote-run status at writing, open release state and no-owner-action statements were independently confirmed. Its warning that run `47789911563` was not evidence while in progress was correct.

Three reporting limitations deserve note:

1. The exact validation outcome is now known and red; any future status text must update from “in progress/not evidence” to terminal red evidence.
2. The mapping of wave-22 numbered nonblocking findings omits wave-22 finding 11 rather than explicitly marking it addressed, obsolete or not applicable.
3. The focused-test counts are plausible and partly corroborated, but the report does not record the exact pytest command lines. I independently reproduced the 79-test owner/revenue/arXiv/paper count and ran a broader 192-test changed-file selection.

## Blocking findings

1. **Exact-head validation is red.** Hosted run `47789911563` completed failure in both tiers. Full tier: 3,138 passed, 2 failed out of 3,140. Extended tier: 3,136 passed, 2 failed, 2 skipped. Both failures reproduce locally.
2. **D307 left `results/ci/final_head_transport/CLOSURE_SCOPE.md` stale after adding pinned observation `0bd8fb03f46aabee.json`.** The generated rendering differs by exactly that missing row.
3. **D313 leaves `tests/test_lane_closedwave_debt.py` contradicting the live lane-tier placement of `revenue-field-cascade-check`.** The test still requires worker-only/closed-wanted; the table now says suite.

## Nonblocking findings

1. Release ordering remains OPEN because the CI receipt layer does not hold; exact-head evidence does not transfer slots or close a wave.
2. Wave 17 remains open and blocked before the first manually reviewed candidate push.
3. Container reproduction debt remains substantial despite real progress: no hosted container execution, no third-party reproduction, no other-machine evidence, and no evidence portable to wave 23.
4. The wave-22 full-pool container receipt is internally consistent and image-corroborated but remains self-reported one-machine local evidence.
5. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists.
6. Release/HF artifacts intentionally name ancestor source commit `ff47424db0b7`; they are not exact-final-head publication evidence.
7. The ten accepted checkpoints are overlapping evidence-engineering/post-hoc work, not ten independent scientific measurements.
8. `git diff --check` has the known generated blank-line-at-EOF blemish in `results/repro/pool_env/execution_packet_w22/README.md`; the deterministic generator emits that byte shape and I did not treat it as a defect.
9. The integration report omits wave-22 nonblocking finding 11 from its mapping and does not record exact focused pytest command lines. These are reporting-discipline issues, not tree defects.
10. The measurement-depth artifact has no top-level `"decision": "D306"` field although sibling artifacts generally carry one; it does carry the lane and is bound by D306 prose. This is traceability friction only.

## Bottom line

**Needs-fix.** The integration is frozen-compliant, privacy-clean and scientifically conservative, and much of the wave-23 evidence machinery is real. But the exact final head is terminally red in hosted validation for two locally reproduced logical defects introduced or exposed by accepted lanes. Repair the D307 generated-scope cascade and reconcile the D313 lane-closedwave classification/test contradiction, then rerun exact-head validation. Until a later exact head is green, this integration must not be treated as ready or as evidence that the wave-23 tree passes its own suite.
