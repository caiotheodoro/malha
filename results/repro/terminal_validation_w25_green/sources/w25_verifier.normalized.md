# malha wave-25 integration — independent verifier report

## Verdict: ready

**Ready as a wave-25 integrated head, with the explicit open boundaries below unchanged.** The decisive change since the integration report cutoff is that exact hosted validation run `48049938119` has now terminated **success** in both tiers at exactly `888beb69f653aeb1b3b4a30112df14af17df563c`. I independently harvested both uploaded receipts, recomputed the content hash they name, checked them with the repository's own receipt verifier, reran the five wave-24 failing pytest nodes, reran the 512-outcome selected corpus, and reran the member-running receipt tier locally. The branch is frozen-compliant, privacy-clean, append-only in the decision log, scientifically conservative, and the wave-24 blocking repairs are real.

This verdict is not wave-17 closure, release closure, owner action, third-party reproduction, publication, upload, arXiv action, or a claim that the accepted lanes are ten independent scientific measurements.

## Scope, clone hygiene and harvesting

`<normalized-home>/repos/w25-shared-work/malha-verifier` did not exist before this verification, so there were no interrupted verifier logs or processes to harvest. I cloned `hillclimb/w25-integrated-malha` fresh from the GitHub remote. The clone is at exactly `888beb69f653aeb1b3b4a30112df14af17df563c`; the remote branch names the same commit. I made no tracked edit, commit, push, tag, pull request, upload, arXiv action, owner decision or adjudication. The final worktree is clean. The locked dev environment was installed with `uv sync --extra dev` into the clone's ignored `.venv`; verifier logs and downloaded artifacts are untracked under `.git/verifier-logs/`.

Before starting heavyweight checks I looked for running validation/reproduction processes and found none. I did not restart or duplicate the already completed broad hosted validation. Local heavyweight or cascade checks were run serially. The broad local pytest run mentioned by the integrator was incomplete at the report cutoff and is not needed or used as evidence here; the completed exact hosted run is stronger evidence.

## Branch, base, topology and frozen compliance

Independently recomputed in the fresh clone:

- `git ls-remote origin refs/heads/hillclimb/w25-integrated-malha` equals local `HEAD`: `888beb69f653aeb1b3b4a30112df14af17df563c`.
- The remote wave-24 base remains `b19087098e62f84b787a640edf77c242f09b812b`; it is exactly the merge base.
- The wave-25 range has **24 commits**, **9 merge commits**, and **115 files changed, 16,532 insertions, 243 deletions**, matching the integration report.
- Every range author and committer is `Caio Theodoro <[email-redacted]>`; commit-message scan found no AI-attribution trailer.
- The ten remote worker branch heads exactly match the ten accepted heads in the integration report and are all ancestors of `HEAD`:
  `9c27e903f4874ce1d8f252b529b863148c774206`,
  `1b78b810601a78cf6f1c0692d5ad6a956c52e528`,
  `aa956597a9c96f2d9a020b9eab80a0ee1b39ae7c`,
  `fdb3e03b188ce8acb798cfda5345cda3e9485b08`,
  `083d1874979d088ea500598e387868aa4c256a44`,
  `ec6e0e3848fa01522ba42b7eb3c7d73e08180aa7`,
  `57e78ce60ad6ced687cdbedbdb9a4e2f62d325bc`,
  `1838d7c92ec790f280426ad5f1720051c4f83603`,
  `1d00dd7fc78e4ebc68e13c7b246739a84e3d5927`, and
  `5d452d94c1ed090c00447d030d5841649460d57a`.
- The first worker head was reached by the initial fast-forward; the other nine are exactly the second parents of the nine explicit merge commits.
- `docs/DECISIONS.md` has **1,026 insertions and zero deletions** in the aggregate range diff. Exactly eleven new headings were appended: D327-D337. No earlier entry was renumbered or deleted.
- The aggregate range diff is empty under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` and `results/v22/`.
- `results/provenance/frozen_bases.json` is a pure append of the wave-24 base row.
- `git diff --check` over the integration range is clean.

Fresh gate runs passed:

- `scripts/decision_metadata.py gate`: 339 entries, latest date first carried by D315, exit 0;
- `scripts/append_only_gate.py gate`: 3 records against 25 bases, 24 descending commits, 11 new headings, exit 0;
- `scripts/frozen_base.py gate`: 25 bases, 14 frozen/sealed paths identical, including the wave-24 base, exit 0.

No dated DECISIONS authorization for frozen-file modification is needed because no frozen file or sealed input moved.

## Exact final-head validation is now terminal green

Hosted run `48049938119` is terminal:

- status `completed`, conclusion **success**;
- head branch `hillclimb/w25-integrated-malha`;
- head SHA exactly `888beb69f653aeb1b3b4a30112df14af17df563c`;
- created `2026-12-08T11:27:30Z`, completed `2026-12-08T12:07:43Z`;
- both jobs, `fresh-clone` and `fresh-clone-tex`, completed success.

I downloaded both artifact zips directly from the Actions artifact endpoint:

- extended artifact `validation-receipt-888beb69f653aeb1b3b4a30112df14af17df563c`: zip SHA-256 `342f8648d2cb386d404c67aac3b92bc254baf36704eb8c429c3affe25032b88f`; inner receipt SHA-256 `16eab1f4c393155de18cb437cfc44322831061937b18206739046ff9c97a12f6`;
- full artifact `validation-receipt-full-888beb69f653aeb1b3b4a30112df14af17df563c`: zip SHA-256 `77c3d434dbc2b49f4d2edaf73a4396824211ffa6e553452d1321f8889aaec61d`; inner receipt SHA-256 `6d463d7bb5d47d695eca85110208177d89ad6e6b5a368b02bab25170d7555f30`.

The Actions artifact metadata digests are exactly those two zip hashes. A head-SHA run query shows only this completed successful `repro` workflow run at `888beb69f653aeb1b3b4a30112df14af17df563c`. Both receipts name the exact pushed commit and content-tree hash `ba072dc7b3d635f33ebe33ba18b18c00323e4154876e36a950b63e8dd1082023`. I independently recomputed the same hash in the verifier clone using `scripts/ci_validate.py` logic. Both receipts record a clean tree before and after, no files changed by validation, `all_steps_passed: true`, no failing tests and no step not passed.

Extended tier:

- **3,226 passed, 2 skipped** in 1,558.69 seconds;
- zero JUnit failures/errors;
- the two skips are the known `pdftotext`-dependent H5 PDF tests;
- all 13 validation steps passed, including lint, privacy, provenance, frozen gate, `repro_v22`, pool sample, export, realism, missing-cells, final-head and lane-tier checks;
- lane receipt tier: **44 of 44 members as expected** at the exact head.

Full TeX tier:

- **3,228 passed, 0 skipped** in 1,338.36 seconds;
- zero JUnit failures/errors;
- all 15 validation steps passed, additionally including `arxiv_check` and `paper_preflight_check`;
- lane receipt tier: **44 of 44 members as expected** at the exact head.

I also ran `scripts/ci_validate.py check --receipt` against both downloaded receipts in the verifier clone. Both exited 0 and were classified `current_green_candidate`: exact head, contents equal to HEAD outside `results/ci/`, no cross-wave reuse, all steps passed. I independently collected the current tree: **3,228 tests in 207 files**, matching the full-tier count.

The two intermediate runs are correctly excluded as evidence: `48048390158` of `0210a2bab4626a89dd146756f366b17ddbaa22ac` and `48049189129` of `3c6e1381bc31eb6b7662a793ca8735bbe855278d` are both completed/cancelled superseded intermediates.

The integration report's statement that run `48049938119` was still in progress at the 2026-12-08T11:46:07Z cutoff was honest and conservative. It is now temporally stale as a current-status statement, but not evidence of misreporting; the terminal green result postdates that cutoff.

## Wave-24 blocking defects: independently verified repaired

The four wave-24 blocking duties are genuinely discharged at this later exact head.

### 1. Third-party execution-proof cascade

The actual SHA-256 of `results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json` is now `d1837b5d434db2de9875fc284b3cc37653bc0d54cbaef68299cb14449608dd10`, and that exact hash is embedded as `readiness_packet.sha256` in `results/repro/thirdparty_execution_proof/THIRD_PARTY_EXECUTION_PROOF.json`. Both `scripts/thirdparty_w21_readiness.py check` and `scripts/thirdparty_execution_proof.py check` exit 0. The artifact continues to disclaim execution/attestation/third-party evidence; this is a generated proof-contract cascade only.

### 2. Final-head export rehearsal and negative control

`results/ci/final_head_export.py` now normalizes every hosted-verdict input to green and then breaks exactly one tier fact under test (`results/ci/final_head_export.py:709-720`), so the already-red hosted bundle exercises a real inconsistent-green control rather than a no-op mutation. `results/ci/final_head_local/REHEARSAL.json` covers all eight bundles and has `all_as_expected: true`. Both `results/ci/final_head_export.py check` and `results/ci/final_head_export.py rehearse --check` exit 0 in the fresh clone.

### 3. Missing-cells quota clock isolation

`scripts/v22_missing_cells.py:journal` accepts a caller clock while retaining wall-clock stamping by default (`scripts/v22_missing_cells.py:1504-1513`). `cmd_window` defines `--now` as the logical clock for the whole invocation and uses it for probe rows (`scripts/v22_missing_cells.py:2020-2025` and `2062-2064`). This isolates the fixture without changing production stamping behavior when no logical clock is supplied.

### 4. Exact regression and validation rerun

I reran exactly the five wave-24 failing nodes in the fresh clone:

```sh
.venv/bin/python -m pytest -q \
  tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it \
  tests/test_thirdparty_execution_proof.py::test_check_cli_is_offline_green \
  tests/test_thirdparty_execution_proof.py::test_committed_proof_contract_is_deterministic_and_never_execution_evidence \
  tests/test_thirdparty_execution_proof.py::test_stale_or_overclaiming_committed_artifact_is_rejected \
  tests/test_v22_missing_cells_quota.py::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once
# exit 0; five dot outcomes
```

The terminal hosted full-tier run is green at the exact integration head, so the prior red validation state is repaired rather than merely hidden. The red wave-24 run remains archived as red evidence.

## Local tests and gates independently rerun

Unless otherwise stated, each exited 0 in the fresh verifier clone:

- exact five-node regression selection above;
- the integrator's 37-file selected pytest corpus: independently collected as **512 tests** and rerun, exit 0 with 512 dot outcomes; I also independently confirmed that all 16 test files changed in the integration range are present in that selection;
- `.venv/bin/python scripts/lane_check_tier.py run --tier receipt`: **44 of 44 members as expected**, exit 0;
- `scripts/lane_check_tier.py --check`: static rule check only, 172 targets (44 receipt, 5 closed-head, 1 existing gate, 19 suite, 103 worker-only), no member run, exit 0;
- `ruff check src tests scripts`;
- `scripts/scrub_provider_ids.py --check`;
- `scripts/release_gate.py keys` — 7,974 files, zero findings;
- `scripts/release_gate.py privacy` — 7,974 files, zero findings;
- `scripts/focused_command_manifest.py validate --integration-report <normalized-home>/repos/hillclimb-notes/w25-reports/malha-integration.md --verifier-report <normalized-home>/repos/hillclimb-notes/w24-reports/malha-verifier.md` — zero problems, all eleven expected rows mapped, exact excerpts present, no unknown numbers;
- `scripts/thirdparty_w21_readiness.py check` and `scripts/thirdparty_execution_proof.py check`;
- `results/ci/final_head_tests.py check` — wave 24 remains red, stored and disclosed;
- `results/ci/final_head_export.py check` and `rehearse --check`;
- `scripts/revenue_field_cascade_fixedpoint.py check` — zero problems;
- `scripts/provenance_consistency.py check` — zero problems;
- `scripts/arxiv_manifest_fixedpoint.py check`;
- `scripts/skip_reconciliation.py --check` and `scripts/skip_profile.py --check`;
- wave-19, wave-21 and wave-23 audit `check` commands, plus wave-24 audit `--check`;
- `results/ci/release_ci_openlayer_model.py check`;
- wave-17 candidate/admission checks;
- `scripts/owner_fp_hf_endgame.py check`;
- `scripts/hosted_container_exactw24_full_execution.py check`;
- `scripts/hosted_validation_w25_trigger_red_evidence.py check`;
- `scripts/repro_pool_evidence.py check` and `scripts/repro_pool_container_readiness.py check`;
- `scripts/training_claim_gate.py --check` — 30/30 count spans current;
- `scripts/claim_readability_audit.py --check` — 8 rules hold;
- publication, owner-dossier, operator-packet, external-evidence, exact-final-head alignment, hosted-container intake/binding, post-hoc H5, integration-traceability, FP-human-packet, export-tracking, closed-wave readiness/activation, HF-cascade, H5-wording and release-ordering-invariant checks.

`release_ordering.py status` and `release_ordering.py check` still exit 1 as expected: index/preflight/cross-gzip/offline-proof hold only against their ancestor source; CI does not hold because the preserved wave-16 slot bytes are stale/moved non-evidence. Release ordering remains STALE/OPEN.

## Artifact reproducibility and hosted container evidence

`scripts/verify_arxiv_package.py --check` exited 0 locally: 60 files, package SHA-256 `60e88c036dc048f35d91c0535f7983c6e14373c63687699f77347eae19b12f6f`, 61 pages under pdfLaTeX and 61 under tectonic. `scripts/paper_preflight.py --check` exited 0: 55 pass, 0 fail, 11 non-gating observations. The full hosted tier independently passed both steps.

I did not rerun the completed hosted broad validation or the already executed full-pool container generation. I did independently reobserve the D336 hosted container run and artifact:

- Actions run `48030398149` is completed/success on worker branch `hillclimb/w25/malha-HEAVY_ALLOWED-container-fullpool-exactw24-reproduction`, trigger commit `8f7e23f1f43065fb82fa0e6718d68e03e39b50bb`;
- its sole job `hosted-container-exactw24-full` completed success;
- artifact `16156395835` has digest `sha256:1ffd444f18aa7afa2c0a33fcbb5e47cc33a863f767c41f8875ae3288a1412cb8`, matching the pinned observation;
- the artifact zip I downloaded has exactly that SHA-256;
- the inner `hosted_container_receipt.json` hashes to `99641dded061caf72cd2bb7fadcd82efbbb505268c2cf8e2d3dfbbfd86460269`, matching the committed preserved receipt;
- the receipt names reproduction commit `b19087098e62f84b787a640edf77c242f09b812b`, runner `github-actions`, network `none`, full scope, outcome `reproduced_full`, 270 worlds regenerated and 270 matching.

The workflow itself checks out the exact wave-24 commit, validates the branch/ref boundary, builds the exact image, enforces full scope/network-none/one-worker/all-worlds-match, and uploads the receipt (`.github/workflows/repro-pool-container-w25-exactw24-full.yml:31-100`). This is real narrow evidence, but the artifact correctly says it is not third-party, independent-operator, arbitrary-machine, exact wave-23, later-commit or whole-repository validation evidence.

## Secrets, privacy and owner-action hygiene

The release key-shape and privacy gates passed over 7,974 files with zero findings. My independent scan of added range lines for common GitHub/OpenAI/Hugging Face/AWS token shapes, bearer literals and private-key blocks found zero hits. A scan for AI-attribution strings produced no true hit; one regexp initially matched the ordinary word “regenerated” as a substring, not attribution. `git ls-files 'docs/private*'` is empty.

Remote state independently observed:

- zero open GitHub pull requests;
- tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`;
- the only GitHub release object remains the pre-existing draft for `v2.1-corrected-artifacts`;
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remains at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`.

I found no upload, credential use, owner decision, human adjudication, release action, arXiv submission or pull request.

## Generated-number discipline and scientific framing

No source, taxonomy, contract, agent instruction, pre-registration or sealed result input moved. README did not change. Paper-visible changes are generated artifacts/macros/PDF bytes. The provenance macro diff is limited in substance to advancing the last decision macro from D326 to D337; the arXiv fixed point, preflight, claim-count and readability gates all pass.

The new evidence is framed narrowly. D336 repeatedly separates full-pool container reproduction from validation, third-party execution, independent operation and later commits. The owner binder records no decision, label, attestation, external evidence capture, network use, upload, publication, tag, release closure or pull request. I found no scientific overclaim in the tree.

## Wave-24 numbered nonblocking findings: actual disposition

The wave-24 verifier had eleven numbered nonblocking findings. Their wave-25 state is:

| # | wave-24 finding | independently verified wave-25 state | reading |
|---:|---|---|---|
| 1 | Release ordering remains STALE/OPEN | Still true; `release_ordering.py status` and `check` exit 1, and the CI layer does not hold. | intentionally preserved |
| 2 | Wave 17 remains open | Still true; remote wave 17 is unchanged at `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`. D334 reobserves only. | intentionally preserved |
| 3 | Container reproduction debt remains substantial | Materially narrowed: exact wave-24 GitHub-hosted full-pool container evidence now exists, 270/270 worlds. Still no third-party, independent-operator, arbitrary-machine, exact wave-23 or later-commit/wave-25 container evidence. | partial progress; core debt preserved |
| 4 | Wave-22 full-pool receipt remains self-reported one-machine local evidence | Still true. `container_receipt_w22_operator_full.json` is local and `hosted_run: false`; neither D321 nor D336 upgrades it. | intentionally preserved boundary |
| 5 | Owner decisions/adjudication/attestations open | Still true. The D335 binder says seven owner items open, 24 external slots unfilled, 22 required attestations unsupplied, no labels/decisions. | intentionally preserved; machinery improved |
| 6 | Release/HF artifacts name ancestor source | Still true. They name `ff47424db0b703f8fad47f864426ba9cdaf36010` and are not exact-final-head publication evidence; no upload/republication occurred. | intentionally preserved |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true. Wave-25 worker diffs overlap materially in the final-head export control/rehearsal, quota clock, third-party proof, lane-tier probe/coverage and frozen-base bookkeeping. | honestly bounded |
| 8 | Wave-24 report's numbered-finding mapping was misaligned and not validator-recognized | Addressed as successor-report machinery. The D332 validator exits 0 on the wave-25 integration report against the wave-24 verifier report: all eleven rows mapped exactly once, exact excerpts present, no unknown rows. The external wave-24 report itself is unchanged. | addressed as reporting machinery |
| 9 | Generated blank-line/trailing-whitespace blemishes intentionally preserved | Still true. Wave-25 did not rewrite historical generated bytes; the wave-25 diff itself is `git diff --check` clean. | intentionally preserved generated byte shape |
| 10 | Stale broad-test-count wording | Corrected for wave 25: the integration report says 3,228, and my fresh collection is also 3,228. | addressed |
| 11 | Sibling Python environment reuse | Addressed for integration-phase verification and this verification: both use locked `.venv` environments. Worker-phase sibling-environment provenance remains historical but is not needed for the decisive evidence. | addressed for current evidence |

## Are the ten accepted checkpoints real improvements?

Yes, but mostly as overlapping evidence-engineering and validation-hygiene improvements, not independent scientific measurements.

| checkpoint | independently verified assessment |
|---|---|
| D327 exact-head red validation endgame | Real red-evidence preservation and correct diagnosis of the three blocking roots. It does not itself prove green; the later exact hosted run does. |
| D328 adversarial verifier-integration audit | Real hostile-audit value. It supplies the stronger final-head negative control, caller-clock formulation, corrected reporting traceability and machine-visible mapping repair. |
| D329 final-head rehearsal/control lane | A real but overlapping diagnosis/repair lane. Integration used the stronger adversarial formulation; accepting it as a checkpoint is reasonable, but it is not independent evidence. |
| D330 quota clock isolation lane | Correct root-cause lane, overlapping D327/D328. The final caller-clock formulation passes exact regression and full validation. |
| D331 third-party proof cascade | Real narrow generated-cascade repair. The proof now binds the current readiness hash; it remains proof-contract evidence only. |
| D332 focused-command/reporting manifest | Real durable reporting machinery. The validator independently passes on the wave-25 report with exact rows/excerpts and no unknown findings. |
| D333 release-CI open-layer repair | Real semantic separation of freshness/evidence advancement. It deliberately moves no receipt slot or release-ordering state. |
| D334 wave-17 lawful endgame | Real reobservation/blocker sharpening only. Wave 17 remains open. |
| D335 owner/FP/HF evidence endgame | Real cross-cascade open-state binder with negative controls. It creates no decision, label, attestation, capture or publication. |
| D336 exact wave-24 hosted full-pool container evidence | The most substantive new evidence improvement: independently corroborated GitHub-hosted full-pool container reproduction, 270/270 worlds, at exact wave-24 head. It remains one-runner, non-third-party, non-independent, non-arbitrary-machine and not later-commit/validation evidence. |

Independent overlap recomputation across the ten worker diffs found 14 shared paths beyond the inevitable DECISIONS collision, including `results/ci/final_head_export.py`, `results/ci/final_head_local/REHEARSAL.json`, `scripts/v22_missing_cells.py`, `results/repro/thirdparty_execution_proof/THIRD_PARTY_EXECUTION_PROOF.json`, lane-tier probe/coverage files and matching tests. Acceptance is justified, but the count “10” must not be read as ten orthogonal scientific results.

## Integration-report accuracy

The integration report's topology, base, frozen diff, decision counts, worker ancestry, run identifiers, pending-validation disclosure, selected-test command, gate claims, frozen compliance and open-boundary statements are accurate. The report was honest not to claim green validation while the exact hosted run was pending.

Two qualifications are now appropriate:

1. The exact hosted validation section is cutoff-stale: the run has since completed green. That is new evidence, not a retroactive falsehood.
2. The prose near the top says the terminal state is “reported in the validation section below,” while the validation section actually reports only the cutoff-pending state. This is a minor wording blemish; the section itself is explicit that no terminal claim is made.

No cascade or validation claim I spot-checked contradicted the fresh clone. In particular, the integration operator log used the correct wave-24 audit invocation (`--check`) and correct release-CI path; the committed outputs also pass those checks independently here.

## Blocking findings

None.

## Nonblocking findings

1. Release ordering remains STALE/OPEN because the CI receipt layer does not hold; exact-head green validation does not transfer slots or close a wave.
2. Wave 17 remains open and blocked before the first manually reviewed candidate push.
3. Container reproduction debt remains substantial despite real progress: there is still no third-party execution, independent-operator evidence, arbitrary-machine evidence, exact wave-23 container evidence or later-commit/wave-25 container evidence.
4. The wave-22 full-pool container receipt remains self-reported one-machine local evidence; D336 does not upgrade it.
5. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists.
6. Release/HF artifacts intentionally name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; they are not exact-final-head publication evidence.
7. The ten accepted checkpoints overlap evidence-engineering/post-hoc work; they are not ten independent scientific measurements.
8. The historical generated blank-line-at-EOF/trailing-whitespace blemishes remain intentionally preserved byte shape. This is cosmetic debt, not evidence fabrication.
9. The D336 trigger-red binding carries the inherited field `other_runs_of_the_commit_not_green: [48030398149]` even though run `48030398149` is the successful container workflow. The cause is visible in the intake machinery: non-pinned runs are stored with empty job arrays (`results/ci/final_head_tests.py:515-517`), while `run_green` requires a non-empty jobs array (`results/ci/final_head_tests.py:455-458`), and the field is copied into the binding (`scripts/hosted_validation_w25_trigger_red_evidence.py:138`). In this instance the pinned ordinary validation run is independently red, so the verdict is unaffected and the misclassification is conservative, but the field name is misleading for a successful non-validation workflow and should be renamed or made job-aware in successor work.
10. The integration report remains a cutoff report that says exact validation was pending. That was accurate at 2026-12-08T11:46:07Z, but any successor readiness or closure document must use the terminal green run `48049938119` rather than repeat the pending state.
11. The arXiv package is byte-reproducible and preflight passes, but preflight still reports 11 non-gating observations, including generated unused macros, Type 3 fonts and hyphen/minus typography in generated tables. These do not block the package or this integration.

## Bottom line

**Ready.** The integration head `888beb69f653aeb1b3b4a30112df14af17df563c` is frozen-compliant, decision-append-only, privacy-clean and scientifically conservative; the wave-24 blocking defects are genuinely repaired; the exact hosted validation of this precise head has completed green in both tiers; and the strongest local targeted checks independently pass. This does not close wave 17, release ordering, owner/adjudication/external-evidence debt, third-party/independent reproduction debt, publication or arXiv boundaries.
