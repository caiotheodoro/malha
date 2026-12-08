# malha wave-24 integration — independent verifier report

## Verdict: needs-fix

**Not ready.** The branch topology, merge ancestry, frozen-file compliance, privacy posture, decision-log append discipline, scientific framing and most generated/evidence cascades are real. In particular, the two wave-23 blocking defects are genuinely repaired at this head. However the exact hosted validation of the final pushed head has now terminated **failure**, and the failures are reproducible logical/generated-artifact defects rather than runner noise.

Hosted run `48014244814` of exact head `b19087098e62f84b787a640edf77c242f09b812b` completed failure in both tiers. I downloaded the receipts and independently reproduced all five pytest failures in a fresh verifier clone. Both tiers also fail the member-running lane-tier step because `thirdparty-execution-proof-check` is red. The exact-head failures are:

1. `tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it`
2. `tests/test_thirdparty_execution_proof.py::test_check_cli_is_offline_green`
3. `tests/test_thirdparty_execution_proof.py::test_committed_proof_contract_is_deterministic_and_never_execution_evidence`
4. `tests/test_thirdparty_execution_proof.py::test_stale_or_overclaiming_committed_artifact_is_rejected`
5. `tests/test_v22_missing_cells_quota.py::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once`

The integration report did **not** claim a green validation result; it correctly said the run was in progress and not evidence at report time. That disclosure was honest. The terminal evidence is nevertheless red, so this integration cannot be accepted as ready.

## Scope, clone hygiene and harvesting

`<normalized-home>/repos/w24-shared-work/malha-verifier` did not exist before this verification; there were no interrupted verifier logs or processes to harvest. I cloned `hillclimb/w24-integrated-malha` fresh, made no tracked edit, commit, push, tag, pull request, upload, arXiv action, owner decision or adjudication, and finished with the worktree clean at `b19087098e62f84b787a640edf77c242f09b812b`.

I harvested the terminal hosted run and both artifact receipts into `.git/verifier-logs/artifacts/`. My verifier logs are under `<normalized-home>/repos/w24-shared-work/malha-verifier/.git/verifier-logs/`; none is tracked. I did not rerun the already completed broad hosted validation. Before considering duplicative heavy local generation I observed an unrelated contabench validation process on the shared VM; given the exact hosted validation was already terminal, I did not start a redundant broad local suite or heavy pool run. Heavier local checks were run serially.

## Branch, base, lane topology and frozen compliance

Independently recomputed:

- `git ls-remote origin refs/heads/hillclimb/w24-integrated-malha` equals local `HEAD`: `b19087098e62f84b787a640edf77c242f09b812b`.
- The remote wave-23 head remains `811a912bd6594648034bf5be738e4c2973ff6bb4`; the merge base is exactly that commit.
- The wave-24 range has **29 commits**, **10 merge commits**, and **123 files changed, 14,199 insertions, 1,308 deletions**, matching the integration report.
- Each of the ten supplied worker heads is an ancestor of HEAD and is exactly the second parent of its corresponding merge commit:
  `943d86f5f8fd0f1ceaa9babafb51784eda37825e`,
  `61f33bc773c7e5e7256f2edf96fa910b33cfa4ef`,
  `e89397e720eb05da5fcc3cdc3aaf6f23716d05a7`,
  `ccb516b4e69e29f0a67691f3e150d4507cf5d18d`,
  `d61c5f2c5f0c9a07016d6df545d3132587935b65`,
  `49a31652fbfe63c5bad2cd01f37a1e9ebc08269d`,
  `b41882e280e4b02f9235054273b00d65d52c1bff`,
  `5476abbcd0f777f5299d711fdc9d0d42ed19713c`,
  `c5e23fb3bff648c04c135f3988f3614b1034b8e7`, and
  `f37229fc3717272286d768283c8003f398b6b865`.
- Every range author and committer is `Caio Theodoro <[email-redacted]>`; I found no AI-attribution trailer.
- Exactly twelve new `## D` headings were appended: D315-D326. `docs/DECISIONS.md` has 976 insertions and zero deletions in the aggregate range diff.
- The aggregate diff is empty under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` and `results/v22/`.

My fresh gate runs passed:

- `scripts/decision_metadata.py gate`: 328 entries, latest date first carried by D315;
- `scripts/append_only_gate.py gate`: 3 records against 24 bases, 29 commits descending from wave 23, 12 new headings;
- `scripts/frozen_base.py gate`: 24 bases, 14 frozen/sealed paths identical, including the wave-23 base.

No dated DECISIONS entry is needed for frozen files because none moved.

## Exact final-head validation: terminal hosted red evidence

Run `48014244814` is terminal:

- status `completed`, conclusion **failure**;
- head branch `hillclimb/w24-integrated-malha`;
- head SHA exactly `b19087098e62f84b787a640edf77c242f09b812b`;
- created `2026-12-08T07:51:24Z`, updated `2026-12-08T08:51:03Z`;
- both workflow jobs, `fresh-clone-tex` and `fresh-clone`, completed with conclusion failure; inside both receipts the pytest tier failed and the later lane-tier member probe also failed.

I downloaded both artifacts:

- extended-tier artifact `validation-receipt-b19087098e62f84b787a640edf77c242f09b812b`, artifact zip SHA-256 `74fd50d2122dd408dcdaebe2d4d561468a59f4d86a16df9d7fd2a60836177903`; inner receipt SHA-256 `03b8961d4419374985f082c9392a8fa63cdcc1ff5b7bd8b15f8806e6dc41f883`;
- full-tier artifact `validation-receipt-full-b19087098e62f84b787a640edf77c242f09b812b`, artifact zip SHA-256 `3b8c5b73f739ac1fea85357fbfdd0bb22fef06d3598d438d025be415ee7c1e1b`; inner receipt SHA-256 `0467046966b3d6b20dd61890541ec5a76a5b6154d9577502660588f1366e39eb`.

Both receipts name the exact pushed commit and content-tree hash `91da3cb4086e003bfc6cb597dee7f979cbc624706a25e4a6664853bb55cfa1a6`, with clean trees before and after. I independently recomputed the same content-tree hash in the verifier clone.

Extended tier:

- 3,184 tests collected;
- **3,177 passed, 5 failed, 2 skipped**;
- the two skips are the known `pdftotext`-dependent H5 PDF tests;
- `lane_check_tier` also failed with `receipt: RED at b19087098e62: 1 of 42 members: thirdparty-execution-proof-check`.

Full TeX tier:

- 3,184 tests collected;
- **3,179 passed, 5 failed, 0 skipped**;
- `arxiv_check` and `paper_preflight_check` passed;
- `lane_check_tier` failed for the same one receipt-tier member.

Importantly, the non-test evidence steps otherwise passed in both tiers, including lint, privacy, provenance, frozen gate, `repro_v22`, pool sample, export, realism, missing-cells and final-head checks. This is therefore not a broad environmental collapse. It is a small set of reproducible logical/generated-artifact defects.

I reran exactly the five failing tests locally in the fresh verifier clone: **5 failed**. I also reran the two wave-23 blocking tests; both now pass.

## Blocking defect 1: the final readiness refresh left the third-party execution proof stale

Final commit `b19087098e62f84b787a640edf77c242f09b812b` changed only `results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json`, updating its nested matrix hash. That changed the readiness file's own bytes and therefore its SHA-256.

`scripts/thirdparty_execution_proof.py` explicitly embeds the readiness packet hash in the generated execution-proof artifact (`scripts/thirdparty_execution_proof.py:161-185`) and byte-compares the committed generated files (`scripts/thirdparty_execution_proof.py:302-310`). The committed proof still names readiness hash `8a4646b9ab59c1df5348e90bb9120b6fc1428af6e9edd4ec2c7d47a024157be7` (`results/repro/thirdparty_execution_proof/THIRD_PARTY_EXECUTION_PROOF.json:25-30`), while the actual readiness file hashes to `22407bfdc7654b6474244c6b60a0cff7786e5b2339d568a9c3f9ee5b946e4c83`.

Consequently, in the fresh clone:

```text
scripts/thirdparty_execution_proof.py check
# exit 1: stale generated execution-proof file THIRD_PARTY_EXECUTION_PROOF.json
```

This also makes the member-running lane-tier validation step red. The integration report says the late stale readiness input was repaired, but the dependent execution-proof cascade was not regenerated after that final input change. This is the same class of generated-cascade omission that wave-24 was supposed to eliminate.

## Blocking defect 2: the final-head export rehearsal is stale, and the new red hosted bundle exposes a failing negative control

Worker commit `d61c5f2c5f0c9a07016d6df545d3132587935b65` added `results/ci/final_head_local/811a912bd6594648034bf5be738e4c2973ff6bb4/33991a48f14a3769.json`, the consistent red hosted-evidence bundle for wave 23. It did not update `results/ci/final_head_local/REHEARSAL.json`; that rehearsal file still lists only seven bundles and omits the new eighth bundle (`results/ci/final_head_local/REHEARSAL.json:29-31` and the subsequent bundle rows). The owning test requires the committed rehearsal's bundle list to equal the actual store and `all_as_expected` to be true (`tests/test_final_head_export.py:267-280`).

This is not cured merely by regenerating bytes. I ran the owning rehearsal check serially. It rehearsed every existing bundle and reported:

```text
811a912.../33991a48f14a3769.json: 18 step(s), NOT as expected
final head export rehearsal: STALE (.../REHEARSAL.json is not what a rerun gives)
```

A detailed in-memory rerun of just the new bundle shows that its import is consistent/red as expected, but the negative control at `results/ci/final_head_export.py:704-709` fails: the control is named “a hosted row has a tier whose tests are not green and still says green”, yet the mutation only sets `tests_green` false on a bundle whose hosted row is already red. The verifier therefore returns exit 1 (consistent red) rather than the expected refusal exit 2. In other words, this red hosted-only bundle exposes a control construction that no longer constructs the stated adversarial case.

So the repair must both regenerate the rehearsal and reconcile/repair the hosted-red negative control. Simply writing the currently rehearsed record would preserve `all_as_expected: false` and still fail the suite.

## Blocking defect 3: the missing-cells quota test is wall-clock dependent and is now red

`tests/test_v22_missing_cells_quota.py:331-351` uses fixed synthetic timestamps around `2026-12-08T00:00:00Z`. But `scripts/v22_missing_cells.py:journal` stamps probe rows with the real wall clock (`scripts/v22_missing_cells.py:1504-1513`). Once real time passed the synthetic future timestamp, the first successful probe is later than the synthetic quota statement. The window-state episode logic then treats the synthetic episode as dead, `window_verdict` has no live episode and returns `open_unknown` (`scripts/v22_missing_cells.py:684-705`), while the test still expects `statement_expired`.

This failure is not attributable to a wave-24 diff: neither the script nor the test changed in this wave. It is a latent test-isolation defect exposed by the date. That attribution does not make it optional: exact validation of the final head is terminally red, and the test will not become green again by itself. The clock/journal boundary must be made injectable or the fixture otherwise insulated from real time.

## Wave-23 blocking repairs: genuinely repaired

The two wave-23 defects are not merely hidden:

- `results/ci/final_head_transport/CLOSURE_SCOPE.md` now renders all three pinned observations, including `0bd8fb03f46aabee.json`; `final_head_transport.py check` and `scope --check` both exit 0.
- `tests/test_lane_closedwave_debt.py` now distinguishes the pinned wave-17 non-applicability record from the later evidence-based suite placement of `revenue-field-cascade-check`; it keeps `slot-handover-rehearsal-check` worker-only and preserves explicit false-promotion controls.

I reran the exact two previously failing tests locally: both passed. `tests/test_lane_check_tier.py` also passed separately, 25/25. These are real repairs.

## Gates and reproducibility checks independently rerun

Unless otherwise stated, each exited 0 in the fresh verifier clone:

- `ruff check src tests scripts`
- `scripts/scrub_provider_ids.py --check`
- `scripts/release_gate.py keys` — 7,932 files, zero findings
- `scripts/release_gate.py privacy` — 7,932 files, zero findings
- `scripts/lane_check_tier.py --check` — static rule check only: 168 targets (42 receipt, 7 closed-head, 1 existing gate, 18 suite, 100 worker-only), no member run
- `results/ci/final_head_tests.py check` — wave 23 remains red, stored and disclosed in D317
- `results/ci/final_head_transport.py check` and `scope --check`
- `scripts/lane_closedwave_debt.py check`
- `results/ci/release_ci_openlayer_model.py check`
- `results/ci/receipt_index.py --check`
- `scripts/thirdparty_w21_readiness.py check` — the readiness artifact itself is current
- `scripts/skip_reconciliation.py --check`
- `scripts/w19_ready_verifier_audit.py check`
- `scripts/w21_verifier_integration_audit.py check`
- `scripts/w23_verifier_integration_audit.py check`
- `scripts/revenue_field_cascade_fixedpoint.py check` — zero problems
- `scripts/arxiv_manifest_fixedpoint.py check`
- `scripts/paper_preflight.py --check` — 55 pass, 0 fail, 11 non-gating observations
- `scripts/publication_evidence_package.py check --current`
- `scripts/owner_decision_execution_dossier.py --check`
- `scripts/owner_operator_evidence_packet.py --check`
- `scripts/owner_external_evidence_deepening.py --check`
- `scripts/release_exact_finalhead_alignment.py check`
- `scripts/w17_candidate_push_endgame.py check`
- `scripts/w17_closure_resume_admission.py check`
- `scripts/hosted_container_push_execution.py check` — exact-worker-commit hosted sample binding current, 12/12 worlds, explicitly not full-pool or third-party evidence
- `scripts/hosted_container_dispatch_intake.py check`
- `scripts/posthoc_h5_measurement_depth.py --check`
- `scripts/integration_report_traceability.py --check` — the committed control artifacts are current
- `scripts/fp_adjudication_humanpacket_ops.py --check` and `verify`
- `results/ci/final_head_export_tracking.py check` — wave 16 remains `CLOSED_AS_NON_EVIDENCE` with zero local rows
- `results/ci/final_head_export.py check` — all eight stored bundles are individually consistent; this does not cure the rehearsal defect
- `scripts/lane_closedwave_readiness.py check` and `scripts/lane_closedwave_activation.py check`
- `scripts/repro_pool_evidence.py check` and `scripts/repro_pool_container_readiness.py check`
- `scripts/provenance_consistency.py check` — zero problems
- `scripts/hf_builder_cascade.py check`
- `scripts/release_ordering.py invariants`
- `scripts/training_claim_gate.py --check` — 30/30 count spans current
- `scripts/claim_readability_audit.py --check` — 8 rules hold
- `scripts/release_record_ledger.py check`
- `scripts/h5_first_read_wording.py check`
- `scripts/h5_wording_qualification.py check` — 26 listed sentences in 5 files

`results/ci/final_head_export.py rehearse --check` exits 1 as described above. `scripts/thirdparty_execution_proof.py check` exits 1 as described above.

`scripts/release_ordering.py check` and `status` exit 1 as expected: index/preflight/cross-gzip/offline-proof hold only against their ancestor source; CI does not hold because the preserved wave-16 slot bytes are stale/moved non-evidence. Release ordering remains STALE/OPEN.

Artifact reproducibility:

- `scripts/verify_arxiv_package.py --check` exited 0 locally: 60 files, package SHA-256 `a68a2bb316a8fb15636a15e6de54b65f253932f434801e0d7f7fe5b830984ad6`, 61 pages under pdfLaTeX and 61 under tectonic.
- At the exact hosted head, `repro_v22`, pool-sample, export, realism and missing-cells steps passed in both validation tiers. I did not duplicate those heavy completed hosted steps locally on the shared VM.

## Secrets, privacy and owner-action hygiene

The key-shape and privacy gates passed over 7,932 files with zero findings. My independent scan of added diff lines for common GitHub/OpenAI/Hugging Face/AWS token shapes, bearer literals, private-key blocks and AI-attribution strings found no secrets or attribution. The only `docs/private` matches were report text describing the scan pattern, not private paths; `git ls-files 'docs/private*'` is empty.

Remote state independently observed:

- zero open GitHub pull requests;
- tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`;
- the only GitHub release object remains the pre-existing draft for `v2.1-corrected-artifacts`;
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remains at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`;
- the only runs on the integration branch are the terminal red final-head run and the cancelled intermediate `repro` run; the worker-hosted container workflow did not execute on the integration branch.

I found no upload, credential use, owner decision, human adjudication, release action or arXiv submission.

## Generated-number discipline and scientific framing

No source, taxonomy, contract, agent instructions, pre-registration or sealed result input moved. README did not change. Paper-visible changes are generated provenance/paper artifacts, and the generated-number/wording gates above pass. The H5 measurement-depth diff is materially additive traceability: it now carries top-level `decision: D306`; the underlying measurements and guarded claim boundaries are unchanged. The artifact continues to label itself post hoc/exploratory and forbids confirmatory framing.

The D321 hosted container evidence is framed tightly: one GitHub-hosted exact worker commit, one runner, sample scope, 12/12 sampled worlds, network none. It does not claim full-pool, third-party, independent-operator, other-machine, wave-23-exact or wave-24-exact reproduction. The branch-scoped workflow really is confined to the worker branch and an explicit commit-message token.

I found no scientific overclaim in the tree. The blocking problem is validation/generated-artifact consistency, not evidence fabrication.

## Wave-23 numbered nonblocking findings: actual disposition

The wave-23 verifier's `## Nonblocking findings` section had ten numbered items. Their actual wave-24 state is:

| # | wave-23 finding | independently verified wave-24 state | reading |
|---|---|---|---|
| 1 | Release ordering remains OPEN | Still STALE/OPEN; `release_ordering.py status` exits 1 and CI does not hold. | intentionally preserved |
| 2 | Wave 17 remains open | Remote head unchanged at `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`; admission/endgame checks pass but close nothing. | intentionally preserved; evidence deepened |
| 3 | Container reproduction debt substantial | D321 adds real one-runner exact-worker-commit sample evidence, but full-pool hosted, third-party, independent-operator, arbitrary-machine and exact wave-23/24 evidence remain absent. | bounded progress; core debt preserved |
| 4 | Wave-22 full-pool container receipt remains self-reported one-machine local evidence | Still true. The new hosted sample does not reattribute or upgrade that wave-22 full-pool receipt. | intentionally preserved boundary |
| 5 | Owner decisions/adjudication/attestations open | Still open. D323 adds hash-only operational machinery; owner/operator checks explicitly say no decision or label exists. | intentionally preserved; machinery improved |
| 6 | Release/HF artifacts name ancestor source | Still true. D322 adds exact-final-head alignment evidence but no byte-exact republication/upload. | clarified; boundary remains |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true and explicitly admitted in D326. | honestly bounded |
| 8 | Generated blank-line-at-EOF blemish in wave-22 execution packet | The file still ends with the generated blank line; the wave-23 range `git diff --check` still reports `new blank line at EOF` for it. Wave 24 additionally preserves four trailing-whitespace lines inside the normalized evidence copy, openly disclosed by the integrator. | intentionally preserved generated byte shape; new blemish disclosed |
| 9 | Wave-23 report omitted finding 11 and exact focused commands | Partly addressed as machinery: D324 creates a machine control and addendum, does not invent unavailable original commands, and the wave-24 report gives exact commands for the lane-tier test. But the wave-24 mapping itself is defective; see below. | partly addressed, with a new reporting defect |
| 10 | H5 artifact lacks top-level D306 decision | Addressed. `results/v23_h5_measurement_depth/measurement_depth.json` now has top-level `decision: D306`, and the owning check passes. | addressed |

### The integration report's mapping table is itself misaligned

The integration report's section “Wave-23 verifier numbered nonblocking findings” does not actually map those ten findings. Rows 1-3 and 7 line up, but row 4 is lane aggregation rather than the self-reported wave-22 full-pool receipt, row 5 is the wave-16 local-row absence rather than owner decisions, row 8 is release/HF rather than the whitespace blemish, row 9 is the prior clone/provenance limitation rather than the reporting-command omission, row 10 is pending validation rather than the H5 decision field, and row 11 is not even a numbered wave-23 nonblocking finding. This appears to mix the wave-22-finding table from the wave-23 report with the actual wave-23 nonblocking list.

Moreover, running the D324 validator as documented against the wave-24 integration report and wave-23 verifier report exits 1. It does not recognize the mapping table under this heading and reports all ten expected finding rows missing. Even if the heading parser were relaxed, row 11 would be unknown. This is not a scientific evidence defect, but it is a recurrence of the exact reporting-traceability problem D324 claimed to make machine-refused.

## Are the ten accepted checkpoints real improvements?

Mostly yes within evidence engineering, but two cascades are defectively incomplete and one reporting repair is overstated:

1. **D315 closure-scope repair:** real improvement; independently verified green.
2. **D316 closed-wave classification repair:** real improvement; independently verified green with stronger distinctions and controls.
3. **D317 red-evidence archival:** real preservation of terminal wave-23 red evidence; no red bytes hidden.
4. **D319 wave-17 endgame:** real narrow reobservation/sharpening; closes nothing.
5. **D320 release-CI open-layer repair:** real scoping semantics in part, but defectively integrated because the new exported red bundle was not rehearsed and exposed the failing hosted-red negative control.
6. **D321 hosted container sample:** substantive narrow hosted reproduction evidence; correctly bounded and corroborated by pinned run/job/artifact observations, but not full-pool/third-party/independent evidence.
7. **D322 exact-final-head alignment:** real clarification/evidence cascade; no publication or upload boundary moved.
8. **D323 human-packet operationalization:** real operational machinery; no labels, judgments or owner decision exist.
9. **D324 reporting/measurement discipline:** real H5 traceability repair and a real machine-control artifact, but the wave-24 integration report's own numbered-finding mapping is wrong/not machine-recognized.
10. **D325 adversarial audit:** useful overlap and independent reproduction/repair evidence, but it did not catch the final-head export rehearsal or third-party execution-proof cascade failures.

Thus the accepted checkpoints are real in the narrow sense, but they are overlapping evidence-infrastructure repairs rather than ten independent scientific measurements, and they do not produce a green integrated head.

## Integration-report accuracy

The integration report's topology, base, frozen diff, decision counts, run identifier/head SHA, pending-validation disclosure, open-boundary statements and most cascade claims are accurate. Its warning that run `48014244814` was not evidence while in progress was correct and conservative.

Three qualifications now apply:

1. The terminal validation result is red and must be incorporated into any successor report.
2. The structured integration summary's claim that third-party proof/readiness checks exited 0 is not true at the final pushed head: readiness passes, but `thirdparty_execution_proof.py check` fails. The detailed report does not list that command in its final cascade block, so this may be a summary/ordering error rather than an intentional falsehood; either way it is inaccurate for the final head.
3. The numbered nonblocking-finding mapping is substantively misaligned and does not satisfy the D324 validator when applied to the wave-24 report.

## Blocking findings

1. **Exact-head validation is red.** Hosted run `48014244814` completed failure in both tiers at exact head `b19087098e62f84b787a640edf77c242f09b812b`; all five failing tests reproduce locally.
2. **The final readiness refresh left `THIRD_PARTY_EXECUTION_PROOF.json` stale.** The committed proof embeds readiness hash `8a4646...`; the actual readiness file hashes to `22407bf...`. The proof check and lane-tier member step fail.
3. **The final-head export rehearsal is stale and the new red hosted bundle exposes a failing negative control.** The rehearsal omits the new wave-23 bundle; a fresh rehearsal reports that bundle `NOT as expected` because the hosted-red mutation does not construct the stated inconsistent-green control.
4. **The missing-cells quota test is wall-clock dependent.** It mixes fixed synthetic December 8 timestamps with real wall-clock journal stamps and now returns `open_unknown` rather than `statement_expired`.

## Nonblocking findings

1. Release ordering remains STALE/OPEN because the CI receipt layer does not hold; exact-head evidence does not transfer slots or close a wave.
2. Wave 17 remains open and blocked before the first manually reviewed candidate push.
3. Container reproduction debt remains substantial despite real sample progress: no full-pool hosted execution, third-party execution, independent-operator evidence, arbitrary-machine evidence or exact wave-23/24 container evidence.
4. The wave-22 full-pool container receipt remains self-reported one-machine local evidence; D321 does not upgrade it.
5. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists.
6. Release/HF artifacts intentionally name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; they are not exact-final-head publication evidence.
7. The ten accepted checkpoints overlap evidence-engineering/post-hoc work; they are not ten independent scientific measurements.
8. The wave-24 integration report's numbered nonblocking-finding mapping is misaligned with the wave-23 verifier report and fails the D324 validator as applied to that report. This is reporting-discipline debt, not evidence fabrication.
9. The generated blank-line-at-EOF blemish in `results/repro/pool_env/execution_packet_w22/README.md` remains intentionally preserved; the wave-24 range also adds four disclosed trailing-whitespace lines in the privacy-normalized wave-23 report copy.
10. The integration report still says “no broad local 3,140-test suite”; the current collected count is 3,184. In context this is clearly inherited wave-23 wording rather than a validation claim, but successor reports should use the current count.
11. The local verifier reused the sibling Python environment rather than installing dependencies, matching the integrator's method. The decisive failures are nevertheless exact hosted failures, so this environment limitation does not affect the verdict.

## Bottom line

**Needs-fix.** The wave-24 integration is frozen-compliant, privacy-clean, scientifically conservative and genuinely repairs the two wave-23 blocking defects. Much of the evidence machinery is real, and the integration report was honest not to claim validation while the hosted run was pending. But the exact final head is now terminally red in hosted validation, with reproducible generated-cascade, rehearsal-control and clock-isolation defects. Repair the third-party execution-proof cascade, the final-head export rehearsal/negative control, and the missing-cells clock isolation; then rerun exact-head validation. Until a later exact head is green, this integration must not be treated as ready or as evidence that the wave-24 tree passes its own suite.
