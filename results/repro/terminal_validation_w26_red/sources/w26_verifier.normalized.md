# malha wave-26 integration — independent verifier report

## Verdict: needs-fix

**Needs-fix, not ready and not reject.** The integration itself is topologically real, frozen-compliant, append-only, privacy-clean and mostly honest in its scientific framing. The wave-26 checkpoints are real bounded improvements, especially the exact wave-25 hosted full-pool container evidence. But the exact integration head is now known to be **validation-red**, not merely validation-incomplete:

- hosted run `48109241008` of exact head `537ea1fefc3de9433682fb43659dba851e30799f` has terminated **failure**;
- its full tier ran the unfiltered suite and recorded **8 failed, 3,282 passed** of 3,290 tests;
- I independently reproduced all eight failures in the verifier clone; and
- the extended tier never entered validation because the micromamba download failed with HTTP 500.

The red failures are repairable generated-cascade staleness in historical audit artifacts, not a frozen-input violation or evidence of fabricated scientific results. That is why the verdict is **needs-fix** rather than reject. As pushed, however, the branch cannot be accepted as ready.

This verdict is not wave-17 closure, release closure, owner action, third-party reproduction, publication, upload, arXiv action, or a claim that the accepted lanes are ten independent scientific measurements.

## Scope, clone hygiene and harvesting

`<normalized-home>/repos/w26-shared-work/malha-verifier` did not exist before this verification, so there were no interrupted verifier logs or validation processes to harvest. Before running checks I looked for running malha validation processes and found none. I did not restart or duplicate broad hosted validation. While this verification was underway the already-started hosted run terminated on its own; I harvested its uploaded receipt and logs rather than rerunning it.

I cloned `hillclimb/w26-integrated-malha` at exactly `537ea1fefc3de9433682fb43659dba851e30799f`. For initial clone speed Git used local object references; I then disabled those alternates, fetched all remote refs directly into the verifier object store, and verified:

- `git fsck --no-dangling`: exit 0;
- no `.git/objects/info/alternates` remains active;
- `HEAD` is still exactly `537ea1fefc3de9433682fb43659dba851e30799f`;
- the validation-relevant content-tree hash outside `results/ci/` is exactly `8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420`, matching the integration report and hosted receipt.

The final worktree is clean. I made no tracked edit, commit, push, tag, pull request, upload, arXiv action, owner decision or adjudication. Logs and downloaded artifacts are untracked under `.git/verifier-logs/` inside the verifier clone. The locked environment was installed with `uv sync --extra dev`. Heavy local checks were run serially.

The prior verifier report read first was `<normalized-home>/repos/hillclimb-notes/w25-reports/malha-verifier.md` (SHA-256 `509fff45106a375f696ec38b5249fc270a897594ca6cdf27e03d347d23608b7a`). The integration report examined was `<normalized-home>/repos/hillclimb-notes/w26-reports/malha-integration.md`: 170 lines, SHA-256 `34da143bb98e0c6f88b3a04f6a5f9427decb1eb3866da2fb3490f8ee93d38808`, matching the integration result.

## Branch, base, topology and frozen compliance

Independently recomputed in the verifier clone:

- `git ls-remote origin refs/heads/hillclimb/w26-integrated-malha` equals local `HEAD`: `537ea1fefc3de9433682fb43659dba851e30799f`.
- The remote wave-25 base remains `888beb69f653aeb1b3b4a30112df14af17df563c`; it is exactly the merge base.
- The wave-26 range has **44 commits**, **10 merge commits**, and **152 files changed, 30,020 insertions, 311 deletions**, matching the integration report.
- Every range author and committer is `Caio Theodoro <[email-redacted]>`; commit-trailer scan found no AI-attribution trailer.
- The ten remote worker heads exactly match the integration report and are all ancestors of `HEAD`:
  `176737b689cf463267a1678e185bff55db28e6ae`,
  `ca2f2bae5a1cc7d95fc604af2d3d50a48eb9ca41`,
  `332a35f7dd488af77d2a074c9999eca24264834a`,
  `cdc18eb74e541a5a9c6b9f2e2d968b3d15834167`,
  `fb157f0012f07fa0b068882ce767b070c9552fc9`,
  `8c9a428cb108144988e3473c4a36b2a6b969b247`,
  `8beae30e6482a509c9d24c4ff923a44608251523`,
  `bc3455644fea6ca3179a814c0f1b359b5939e31e`,
  `f54d828a0fef0364e8b81d514513d0fa5b39c3b6`, and
  `c13ab0dc7ba5c47abd928a9f3ccf3095d9092e39`.
- Each of the ten merge commits has the corresponding worker head as its second parent.
- `docs/DECISIONS.md` has **994 insertions and zero deletions** in the aggregate range diff. Exactly thirteen new headings were appended: D338-D350. No earlier heading was deleted or renumbered.
- The aggregate raw diff is empty under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` and `results/v22/`; this includes content and mode/summary checks.
- `results/provenance/frozen_bases.json` is a pure append of the wave-25 base row.
- `git diff --check` over the integration range is clean.

Fresh gate runs passed:

- `scripts/decision_metadata.py gate`: 352 entries, exit 0;
- `scripts/append_only_gate.py gate`: 3 records against 26 bases, 44 descending commits, 13 new headings, exit 0;
- `scripts/frozen_base.py gate`: 26 bases, 14 frozen/sealed paths identical through the wave-25 base, exit 0.

No dated DECISIONS authorization for frozen-file modification is needed because no frozen file or sealed input moved.

## Positive checks independently rerun

Unless otherwise stated, each exited 0 in the verifier clone:

- `ruff check src tests scripts`;
- `scripts/scrub_provider_ids.py --check`;
- `scripts/release_gate.py keys`: 8,037 files, zero findings;
- `scripts/release_gate.py privacy`: 8,037 files, zero findings;
- `scripts/lane_check_tier.py --check`: static rule check only, **178 targets** (47 receipt, 5 closed-head, 1 existing gate, 19 suite, 106 worker-only), no member run;
- `scripts/lane_check_tier.py run --tier receipt`: **47 of 47 members as expected at `537ea1fefc3d`**, with owner-only shut stages counted as designed exit-2 states;
- the sixteen test files changed in the integration diff: independently collected as **193 tests** and rerun, exit 0 with 193 dot outcomes;
- `scripts/provenance_consistency.py check`: zero problems;
- `scripts/arxiv_manifest_fixedpoint.py check`;
- `scripts/revenue_field_cascade_fixedpoint.py check`: zero problems;
- `scripts/terminalgreen_validation_cascade.py check` and `validate-doc` against the wave-26 integration report;
- `scripts/w25_ready_verifier_integration_audit.py --check`;
- `scripts/release_ci_exacthead_green_binding.py check`;
- `scripts/hosted_validation_w25_exactfinalhead_green_evidence.py check`;
- `scripts/hosted_validation_w25_trigger_red_evidence.py check`;
- `scripts/hosted_container_exactw25_full_execution.py check`;
- `scripts/external_replication_endgame.py check`;
- `scripts/owner_fp_execution_barrier_harness.py --check` and `scripts/owner_fp_hf_endgame.py --check`;
- `scripts/thirdparty_w21_readiness.py check` and `scripts/thirdparty_execution_proof.py check`;
- `scripts/repro_pool_evidence.py check` and `scripts/repro_pool_container_readiness.py check`;
- `scripts/skip_reconciliation.py --check` and `scripts/skip_profile.py --check`;
- prereg-v3 proof, owner package, execution pack, execution certificate and owner packet checks, all preserving `no_push` / `awaiting_owner_decision`;
- owner decision dossier, operator evidence packet, owner external-evidence deepening and publication-evidence-package checks;
- `scripts/w17_candidate_push_endgame.py check` and `scan`: first unheld admission precondition remains `wave17_branch_at_fixedpoint_candidate`;
- `scripts/training_claim_gate.py --check`: 30/30 count spans current;
- `scripts/claim_readability_audit.py --check`: 8 rules hold.

`release_ordering.py status` and `release_ordering.py check` still exit 1 as expected: index/preflight/cross-gzip/offline-proof hold only against ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; the CI receipt layer does not hold because the preserved wave-16 slot bytes are stale/moved non-evidence. Release ordering remains intentionally STALE/OPEN.

## Artifact reproducibility and packaging checks

I ran the exact final-head package checks locally:

- `make arxiv-check`: exit 0; committed package equals the manifest, **60 files**, tarball SHA-256 `ad17ee714d82832cf91a7ea711294a0454836615a69b90080a1a737272512045`, 61 pages under pdfLaTeX and 61 under tectonic;
- `make paper-preflight-check`: exit 0; **56 pass, 0 fail, 10 non-gating observations**;
- independent `pdffonts paper/malha.pdf` inspection found **zero Type 3 fonts**.

The remaining preflight observations include the abstract-field length note, generated unused macros, unused paper assets, release-index ancestor-source lag, underfull boxes and hyphen/minus typography in generated tables. They are non-gating and honestly displayed.

## Exact wave-25 hosted container evidence is real but bounded

I independently reobserved and downloaded the wave-25 full-pool container evidence introduced by D342:

- Actions run `48062962817` is completed/success on worker branch `hillclimb/w26/malha-HEAVY_ALLOWED-container-exactw25-fullpool-reproduction`, trigger commit `d154c0685a990535f6da8644fd9e2aeb4981a535`;
- its sole job `hosted-container-exactw25-full` completed success;
- artifact `16171017201` has API digest `sha256:48858aaf38b9f75dde9238a3db0fd75932b7d482bd3a12ac65ff1a08ab53938f`;
- the downloaded zip has exactly that SHA-256 and is 7,732 bytes;
- inner `hosted_container_receipt.json` hashes to `2068580fd4b0a2663d48963afb5b189abb264ce8fd587ccd5b993fd9a3b7be88`, byte-identical to committed `results/repro/pool_env/container_receipt_w25_hosted_full.json`;
- the receipt names reproduction commit `888beb69f653aeb1b3b4a30112df14af17df563c`, runner `github-actions`, network `none`, full scope, outcome `reproduced_full`, 270 worlds regenerated and 270 matching.

The workflow checks out the exact wave-25 commit, validates the branch/ref boundary, builds the exact image, enforces full scope/network-none/one-worker/all-worlds-match, and uploads the receipt (`.github/workflows/repro-pool-container-w26-exactw25-full.yml`). This is real narrow evidence, but the artifact correctly says it is not third-party, independent-operator, arbitrary-machine, exact wave-26, later-commit or whole-repository validation evidence.

## Decisive negative finding: exact wave-26 hosted validation is terminal red

At the integration report cutoff, run `48109241008` was still in progress. During this verification it terminated. I requeried the API rather than relying on the report:

- run `48109241008`: status `completed`, conclusion **failure**, head branch `hillclimb/w26-integrated-malha`, head SHA exactly `537ea1fefc3de9433682fb43659dba851e30799f`, updated `2026-12-08T17:41:26Z`;
- a head-SHA run query shows this is the only Actions run at the exact head;
- job `fresh-clone` completed failure at `2026-12-08T16:44:30Z`;
- job `fresh-clone-tex` completed failure at `2026-12-08T17:41:25Z`.

### Extended tier: infrastructure failure before validation

The failed extended-job log I downloaded has SHA-256 `6f9e41f3e792445223cb09cc86641adf6cf5237a99e7cf844034f882c11b590c`, exactly the hash disclosed in the integration report. It shows:

- `fetching micromamba 2.10.0` at 16:43:21Z;
- `curl: (22) The requested URL returned error: 500` at 16:44:25Z;
- a truncated bzip2/tar failure;
- no `results/generated/ci/` artifact content and no project validation receipt.

The integration report accurately disclosed this infrastructure failure. No extended-tier validation claim can be made.

### Full tier: real validation ran and failed eight tests

The full-tier artifact is present and internally consistent:

- artifact `16195941452`, name `validation-receipt-full-537ea1fefc3de9433682fb43659dba851e30799f`;
- API digest and independently downloaded zip SHA-256: `fa0c86a2dce876bfcc78a4b8244efa582fc44f43c707fb4d734b3e77b5ebaab1`;
- inner `validation_receipt.json` SHA-256: `af041ecce609d0e25dcfbbec3235e9dbb12f1b93c76161b914e1bb4ca4bfdbbd`;
- receipt commit exactly `537ea1fefc3de9433682fb43659dba851e30799f`;
- receipt content-tree hash exactly `8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420`, independently recomputed in the verifier clone;
- tree clean before and after; no files changed by validation;
- **3,290 tests collected; 3,282 passed, 8 failed, 0 skipped** in 2,249.49 seconds;
- every non-test validation step passed, including lint, privacy, provenance, frozen gate, repro, export, realism, missing-cells checks, final-head check, lane receipt tier, arXiv check and paper preflight; the only failed step was `test`.

The eight failing tests are:

1. `tests.test_w17_adversarial_audit::test_the_committed_record_is_current_and_is_its_rendering`
2. `tests.test_w17_adversarial_audit::test_the_record_is_wholly_compared_not_rendering_only`
3. `tests.test_w18_adversarial_audit::test_the_committed_record_is_current_and_is_its_rendering`
4. `tests.test_w18_adversarial_audit::test_the_record_is_wholly_compared_not_rendering_only`
5. `tests.test_w19_ready_verifier_audit::test_the_committed_record_is_current_and_is_its_rendering`
6. `tests.test_w19_ready_verifier_audit::test_the_record_is_wholly_compared_not_rendering_only`
7. `tests.test_w21_verifier_integration_audit::test_the_committed_record_is_current_wholly_compared_and_is_its_rendering`
8. `tests.test_w24_verifier_integration_audit::test_committed_audit_is_current_and_every_guard_holds`

I ran `scripts/ci_validate.py check --receipt` against the downloaded receipt. It classified it `red_or_incomplete_receipt`, exact for this head, not stale in content, with `step test is failed` and eight failing tests recorded.

### Independent local reproduction and root cause

I reran exactly those eight pytest nodes in the verifier clone. Result: **FFFFFFFF**, exit 1. I also ran the five owning audit-check programs directly; all five exited 1:

- `scripts/w17_adversarial_audit.py check` — `hosted_red_causality` differs;
- `scripts/w18_adversarial_audit.py check` — committed audit stale;
- `scripts/w19_ready_verifier_audit.py check` — `scientific_and_frozen_boundary` differs;
- `scripts/w21_verifier_integration_audit.py check` — `corrections_in_this_lane` and `findings` differ, and the smallest corrections are not all current;
- `scripts/w24_verifier_integration_audit.py --check` — committed audit stale.

Comparing committed records with in-memory rebuilds gives precise causes:

- w17: `hosted_red_causality.evidence_sha256` changed from `9a8dcd5550563320be55d00b2bf9701f9456e3e3bec0b89216bf71a95df58f09` to `06f350b5ca1f24b00b59eb991a436a3c62a3e5dac52b163c4258758977aa7431`;
- w18: `hosted_red_causality.evidence_sha256` changed from `ea96f1de31112daccea971e7fd0250ab50f5b0d2e9030b0d99856a8188811228` to `f6d38150f18068738ec8c8203fdfbae8230c785e139893e9200eb888556231f0`;
- w19: `scientific_and_frozen_boundary.last_decision_in_this_tree` is still D337 in the committed artifact but the rebuilt value is D350;
- w21: its correction/finding closure flips false because the w19 artifact is not current;
- w24: committed and recomputed third-party readiness hashes are both now `c3c5f2daaa4a11091c8e946fc71521cfe4814ca62397687ce853ac892f4c96d4`, while the committed audit still records `d1837b5d434db2de9875fc284b3cc37653bc0d54cbaef68299cb14449608dd10`.

These are downstream generated artifacts that were not refreshed after wave-26 cascade changes. This does not look like frozen-input corruption or fabricated evidence. It is nevertheless exactly the kind of stale generated artifact the unfiltered suite is designed to catch, and it must be repaired in a new commit before exact-head validation can be green.

## Integration-report accuracy

The integration report's topology, base, diff statistics, frozen diff, decision counts, worker ancestry, gate claims, receipt-tier claim, remote-state observations, micromamba failure disclosure and open-boundary statements are accurate. The report was honest not to claim terminal green validation while hosted validation was pending.

The report is now cutoff-stale in one decisive respect: it says the full-tier job was still in progress at 17:21Z. That was true then, but the job has since terminated failure. Any successor document must use terminal red run `48109241008`, not repeat the pending state and not treat the local 74% incomplete pytest run as evidence.

One reproducibility defect remains in the report itself: it states a focused wave-26 affected-surface battery of **348 tests, exit 0**, but does not record the exact selectors or command and cites no schema-conformant machine-generated command manifest. I ran `scripts/focused_command_manifest.py validate --integration-report .../w26-reports/malha-integration.md --verifier-report .../w25-reports/malha-verifier.md`: all eleven numbered findings mapped exactly once with exact excerpts, but the validator exited 1 with `focused_pytest_command_lacks_test_selection`; the only exact pytest invocation it could extract was the broad nonterminal `.venv/bin/python -m pytest -q -x`. I therefore could not independently verify the 348 count. I instead independently collected and ran the sixteen test files changed in the integration diff: 193 tests, exit 0. This does not rescue the red unfiltered suite.

## Wave-25 numbered nonblocking findings: actual disposition

The wave-25 verifier had eleven numbered nonblocking findings. Their wave-26 state is:

| # | wave-25 finding | independently verified wave-26 state | reading |
|---:|---|---|---|
| 1 | Release ordering remains STALE/OPEN | Still true; `release_ordering.py status` and `check` exit 1, and the CI layer does not hold. | intentionally preserved |
| 2 | Wave 17 remains open | Still true; remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`, and scan names `wave17_branch_at_fixedpoint_candidate` as first unheld. | intentionally preserved |
| 3 | Container reproduction debt remains substantial | Materially narrowed: exact wave-25 GitHub-hosted full-pool evidence exists, 270/270 worlds, independently downloaded and hash-checked. Still no third-party, independent-operator, arbitrary-machine, exact wave-23 or exact wave-26 container evidence. | partial progress; core debt preserved |
| 4 | Wave-22 full-pool receipt remains self-reported one-machine local evidence | Still true; the wave-25 hosted row explicitly does not upgrade it. | intentionally preserved boundary |
| 5 | Owner decisions/adjudication/attestations open | Still true; owner dossier/binder/barrier checks pass with no decision, label, attestation or external evidence. | intentionally preserved; machinery improved |
| 6 | Release/HF artifacts name ancestor source | Still true; release ordering and preflight identify ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; no upload/republication occurred. | intentionally preserved |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true. My net-diff recomputation found 16 shared non-DECISIONS paths across worker diffs, concentrated in lane-tier rows/probes/coverage, Makefile rows, frozen-base bookkeeping, paper/arXiv outputs and trigger-red semantics. | honestly bounded |
| 8 | Generated whitespace blemishes intentionally preserved | Still true as historical byte shape; the wave-26 aggregate diff itself is `git diff --check` clean. | intentionally preserved generated byte shape |
| 9 | Trigger-red `other_runs...not_green` misclassification | Addressed. Schema `malha-hosted-validation-w25-trigger-red/2` replaces the legacy field; run `48030398149` is `success_with_job_detail_not_stored`, not “not green”; the ordinary red verdict is unchanged. | addressed without changing evidence |
| 10 | Successor must use terminal green wave-25 run, not cutoff-pending state | Addressed. The wave-26 report uses terminal green run `48049938119`; the machine lint passes. I independently observed run `48049938119` completed/success in both jobs at exact wave-25 head `888beb69f653aeb1b3b4a30112df14af17df563c`. | addressed as successor reporting |
| 11 | Eleven arXiv preflight observations including Type 3 fonts | Partially addressed. Type 3 fonts are gone (zero found independently); preflight is now 56 pass/0 fail/10 non-gating observations. Typography, unused macros and ancestor-source notes remain explicit. | partial progress; nonblocking debt preserved |

The numbered findings were therefore either honestly addressed or openly preserved. The new blocking defect is not one of those eleven; it is a wave-26 downstream cascade miss exposed only when the broad hosted suite terminated.

## Are the ten accepted checkpoints real improvements?

Yes, but mostly as overlapping evidence-engineering, validation-hygiene and packaging improvements, not independent scientific measurements.

| checkpoint | independently verified assessment |
|---|---|
| D338 release-CI receipt layer | Real terminal-green byte binding that preserves the stale/open receipt layer and refuses slot transfer. |
| D339 wave-17 lawful endgame | Real blocker sharpening; scan confirms no descendant substitution and no push. |
| D340 terminal-green cascade | Real successor-report lint and terminal green wave-25 evidence preservation. |
| D341 HF exact-final-head alignment | Real alignment/provenance refresh without upload or publication evidence inflation. |
| D342 exact wave-25 hosted container | The most substantive new reproduction evidence; independently corroborated, 270/270 worlds, but narrow one-runner GitHub-control-plane evidence. |
| D343 external replication packet | Real machine-checkable future packet/custody/consequence controls. It performs no execution and fills no evidence slot. |
| D344 owner/FP execution barrier | Real hash-only admission/barrier machinery; every owner decision, label, attestation and external slot remains absent. |
| D345 trigger-red job-aware repair | Real semantic repair confirmed in schema/2; evidence verdict unchanged. |
| D346 adversarial audit | Real hostile-audit value; it exposed the classification and successor-reporting defects now corrected. |
| D347-D348 arXiv/preflight and frozen-base bookkeeping | Real packaging improvement: zero Type 3 fonts independently confirmed; arXiv package byte-reproducible. No arXiv action. |

Acceptance was justified as bounded integration work. It must not be read as ten orthogonal scientific results.

## Secrets, privacy and owner-action hygiene

The release key-shape and privacy gates passed over 8,037 files with zero findings. My independent scan of added range lines for common GitHub/OpenAI/Hugging Face/AWS token shapes, bearer literals and private-key blocks found zero hits. `git ls-files 'docs/private*'` is empty.

Remote state independently observed after the hosted run terminated:

- zero open GitHub pull requests;
- tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`; no `prereg-v3` remote tag;
- the only GitHub release object remains the pre-existing draft for `v2.1-corrected-artifacts` (id `462857952`);
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remains at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`.

I found no upload, credential use, owner decision, human adjudication, release action, arXiv submission or pull request.

## Generated-number discipline and scientific framing

README did not change. No source, taxonomy, contract, agent instruction, pre-registration or sealed result input moved. Paper-visible changes are generated artifacts/macros/PDF bytes, and the arXiv fixed point, preflight, provenance, claim-count and readability gates pass.

The scientific framing is generally conservative. The container evidence is repeatedly bounded as one-runner GitHub-hosted evidence. External replication remains negative for third-party/independent/arbitrary-machine execution. Owner machinery creates no decisions or labels. Release/HF artifacts remain ancestor-source artifacts. I found no scientific overclaim in the tree.

The major generated-discipline exception is blocking: five historical audit cascades are stale at the exact head. This is not a prose transcribed-number problem, but it is a generated-artifact fixed-point failure serious enough to make the unfiltered suite red.

## Blocking findings

1. **Exact-head validation is terminal red.** Hosted run `48109241008` completed failure. The full-tier receipt is exact for `537ea1fefc3de9433682fb43659dba851e30799f` and content hash `8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420`; it records 8 failed and 3,282 passed of 3,290 tests. I reproduced all eight failures locally. The stale generated artifacts are `results/audit/w17_adversarial/AUDIT.json`, `results/audit/w18_adversarial/AUDIT.json`, `results/audit/w19_ready_verifier/AUDIT.json`, `results/audit/w21_verifier_integration/AUDIT.json` and `results/audit/w24_verifier_integration/AUDIT.json` / dependent renderings. These must be regenerated or otherwise lawfully repaired in a new commit, followed by exact validation.
2. **There is no extended-tier validation evidence at the exact head.** The extended job failed before validation because the micromamba download returned HTTP 500; no project tests ran and no extended receipt exists. After the red generated-cascade defect is repaired, a fresh exact-head hosted run is required; the failed run must remain disclosed as red/incomplete evidence.
3. **The integration report fails the repository's durable focused-command traceability control.** The numbered-finding mapping itself is exact, but `focused_command_manifest.py validate` exits 1 with `focused_pytest_command_lacks_test_selection`: the 348-test focused-battery claim has no exact selector set or machine-generated manifest in the report. A successor report must either include the exact focused invocation in machine-readable form or cite a conformant manifest, and must not leave only a count.

## Nonblocking findings

1. Release ordering remains STALE/OPEN because the CI receipt layer does not hold; exact-head green validation, if later obtained, would not by itself transfer slots or close a wave.
2. Wave 17 remains open and blocked before the first manually reviewed candidate push.
3. Container reproduction debt remains substantial despite real progress: no third-party execution, independent-operator evidence, arbitrary-machine evidence, exact wave-23 container evidence or exact wave-26 container evidence exists.
4. The wave-22 full-pool container receipt remains self-reported one-machine local evidence.
5. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists.
6. Release/HF artifacts intentionally name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; they are not exact-final-head publication evidence.
7. The ten accepted checkpoints overlap evidence-engineering/post-hoc work; they are not ten independent scientific measurements.
8. Historical generated whitespace blemishes remain intentionally preserved byte shape; the wave-26 diff itself is whitespace-clean.
9. arXiv preflight still reports ten non-gating observations, including generated unused macros, ancestor-source release-index lag and hyphen/minus typography in generated tables.
10. The integration report was accurate at its cutoff, but any successor document must now describe run `48109241008` as terminal red, not pending.

## Bottom line

**Needs-fix.** The integration head is structurally real, frozen-compliant, decision-append-only, privacy-clean and scientifically conservative; the strongest narrow gates, the 47-member receipt tier, the changed-file tests, the arXiv/package checks and the exact wave-25 container evidence independently pass. The accepted checkpoints are real bounded improvements. But exact-head hosted validation is now terminal red, the eight failures are independently reproducible generated-audit staleness, and the integration report's 348-test focused claim is not machine-reproducible under the durable command control. Repair those cascades and the report evidence discipline in a new commit/report, then rerun exact validation. Do not close wave 17, release ordering, owner/adjudication/external-evidence debt, third-party/independent replication debt, publication or arXiv boundaries on the basis of this head.
