# malha wave-25 integration report

## Verdict and pushed head

**Integration pushed; independent verification and terminal exact validation remain required before any ready/closure reading.** The pushed integration head is:

- branch: `hillclimb/w25-integrated-malha`
- head: `888beb69f653aeb1b3b4a30112df14af17df563c`
- content-tree hash excluding `results/ci/`, recomputed by `scripts/ci_validate.py` logic: `ba072dc7b3d635f33ebe33ba18b18c00323e4154876e36a950b63e8dd1082023`
- accepted worker checkpoints: **10**
- rejected worker checkpoints: **0**

The exact hosted validation run for this head is `48049938119`. At the initial writing of this report it was in progress; its terminal state is reported in the validation section below. Two earlier hosted runs were cancellation evidence only: `48048390158` of intermediate integration commit `0210a2bab4626a89dd146756f366b17ddbaa22ac` and `48049189129` of intermediate integration commit `3c6e1381bc31eb6b7662a793ca8735bbe855278d`. They were superseded while still running because integration cascade defects were found and repaired; neither is validation evidence.

No wave-17 closure, release closure, container closure, owner decision, human adjudication, external attestation, Hugging Face upload, tag, publication, arXiv submission or pull request is claimed. The GitHub push printed only the standard automatic create-pull-request hint; remote observation showed zero open pull requests.

## Wave-24 verifier report read first

I read `<normalized-home>/repos/hillclimb-notes/w24-reports/malha-verifier.md` before merging. Its verdict was needs-fix because exact hosted run `48014244814` of wave-24 head `b19087098e62f84b787a640edf77c242f09b812b` terminated red in both tiers. The four blocking duties were:

1. repair the stale third-party execution-proof cascade;
2. repair the stale final-head export rehearsal and the malformed already-red hosted negative control;
3. isolate the missing-cells quota test from wall-clock time;
4. preserve the red evidence and rerun exact validation.

The first three are repaired in this integration and are covered by exact regression tests and owning-program checks below. The terminal wave-24 run remains red evidence and is archived, not rewritten. Exact validation of the later integration head was rerun by pushing this branch and triggering the hosted workflow; the run's terminal outcome is not claimed unless the validation section below says it completed.

## Base, topology and frozen compliance

Base branch: `hillclimb/w24-integrated-malha` at `b19087098e62f84b787a640edf77c242f09b812b`.

Independently recomputed at the pushed head:

- range size: **24 commits**, including **9 merge commits**;
- aggregate diff: **115 files changed, 16,532 insertions, 243 deletions**;
- new decision headings: **11** (`D327`-`D337`);
- every one of the ten supplied worker heads is an ancestor of `HEAD`;
- every range author and committer is `Caio Theodoro <[email-redacted]>`;
- no range diff exists under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` or `results/v22/`;
- `results/provenance/frozen_bases.json` has the required append-only wave-24 base row and no frozen/sealed path differs from that base;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`.

The first exact-head worker branch fast-forwarded the new integration branch; the other nine worker branches are explicit merge commits. Ancestry, not merge-commit shape, was the acceptance test.

## Checkpoint adjudication

| checkpoint | head | decision after renumbering | integration judgment |
|---|---:|---:|---|
| `exacthead-hosted-red-validation-endgame` | `9c27e903f4874ce1d8f252b529b863148c774206` | D327 | **Accepted.** Highest-priority red-evidence archival and reproduction-driven repair lane. It archives terminal wave-24 run `48014244814`, advances frozen-base bookkeeping and repairs the three blocking roots. It does not claim green validation. |
| `adversarial-w24-verifier-integration-audit` | `1b78b810601a78cf6f1c0692d5ad6a956c52e528` | D328 | **Accepted.** Hostile audit corroborates the terminal red evidence, strengthens the hosted-red negative control beyond the narrow lane, isolates the clock boundary, corrects reporting-traceability machinery and makes the verifier's corrected finding mapping machine-visible. |
| `finalhead-exportrehearsal-negativecontrol-repair` | `aa956597a9c96f2d9a020b9eab80a0ee1b39ae7c` | D329 | **Accepted as a valid checkpoint, with overlapping implementation reconciled.** Its diagnosis and regression evidence are real. The integrated tree uses the stronger adversarial control construction rather than the narrower intermediate mutation. |
| `quota-clockisolation-missingcells-repair` | `fdb3e03b188ce8acb798cfda5345cda3e9485b08` | D330 | **Accepted as a valid checkpoint, with overlapping implementation reconciled.** Its root-cause analysis is correct. The integrated tree uses the adversarial lane's caller-clock formulation, which also preserves production wall-clock behavior when no logical clock is injected. |
| `thirdparty-executionproof-stale-cascade-repair` | `083d1874979d088ea500598e387868aa4c256a44` | D331 | **Accepted.** The cascade repair is narrow and honest. Integration later had to refresh the same readiness/proof pair again because the heavy lane's evidence matrix changed the readiness input; this was done canonically, not hidden. |
| `focusedcommand-manifest-traceability-closure` | `ec6e0e3848fa01522ba42b7eb3c7d73e08180aa7` | D332 | **Accepted.** Durable reporting machinery: exact pytest-command reconstruction, hash-only execution manifests, numbered-finding exact excerpts and overlap tripwires. It does not rewrite external reports or adjudicate substance. |
| `releaseci-stale-openlayer-receipt-repair` | `57e78ce60ad6ced687cdbedbdb9a4e2f62d325bc` | D333 | **Accepted.** Semantic/non-substitution repair only. Release ordering intentionally remains STALE/OPEN; no receipt slot or source/index freshness boundary moved. |
| `wave17-closure-lawful-endgame` | `1838d7c92ec790f280426ad5f1720051c4f83603` | D334 | **Accepted.** Lawful reobservation and blocker sharpening only. It correctly does not push the candidate or close wave 17. |
| `owner-fp-hf-externaldecision-evidence-endgame` | `1d00dd7fc78e4ebc68e13c7b246739a84e3d5927` | D335 | **Accepted.** Cross-cascade open-state binder with negative controls. It makes no owner decision, label, attestation, capture, publication or upload. |
| `HEAVY_ALLOWED-container-fullpool-exactw24-reproduction` | `5d452d94c1ed090c00447d030d5841649460d57a` | D336 | **Accepted with strict boundaries.** Substantive new exact wave-24 GitHub-hosted full-pool container reproduction evidence: 270/270 worlds match on one hosted runner. It is not third-party, independent-operator, arbitrary-machine, exact wave-23, later-commit or whole-repository validation evidence. The separate trigger-commit ordinary validation failure is preserved as red evidence. |

No checkpoint was rejected. This does **not** mean ten independent scientific measurements were produced: the accepted work overlaps heavily in evidence engineering, generated cascades and validation hygiene.

## DECISIONS collision repair

Every worker appended an independent post-hoc entry numbered D327. Integration preserved all ten entries and renumbered them in merge order:

| final number | lane |
|---:|---|
| D327 | `exacthead-hosted-red-validation-endgame` |
| D328 | `adversarial-w24-verifier-integration-audit` |
| D329 | `finalhead-exportrehearsal-negativecontrol-repair` |
| D330 | `quota-clockisolation-missingcells-repair` |
| D331 | `thirdparty-executionproof-stale-cascade-repair` |
| D332 | `focusedcommand-manifest-traceability-closure` |
| D333 | `releaseci-stale-openlayer-receipt-repair` |
| D334 | `wave17-closure-lawful-endgame` |
| D335 | `owner-fp-hf-externaldecision-evidence-endgame` |
| D336 | `HEAVY_ALLOWED-container-fullpool-exactw24-reproduction` |
| D337 | wave-25 integration entry |

Lane-owned script, test, document and generated-artifact references moved with their lane number. No wave-24-or-earlier entry was renumbered or edited. `scripts/decision_metadata.py gate` and `scripts/append_only_gate.py gate` pass at the pushed head.

## Conflict and cascade resolution

The important integration choices were:

1. **Final-head negative control.** The narrow lane and adversarial lane conflicted. Integration kept the adversarial version: every hosted-verdict input is normalized green except the single tier fact under test, so the control really constructs the stated overclaim even when the original hosted row is already red. Red bundle bytes were not rewritten.
2. **Missing-cells clock.** Integration kept the adversarial `ts_epoch` formulation. `--now` is a logical invocation clock for probe rows; production rows without `--now` remain wall-clock stamped when written.
3. **Lane-tier probe union.** Owner and heavy lanes each added probe rows while the adversarial lane refreshed `final-head-local-check`. Integration merged the rows, reran targeted probes for `final-head-local-check`, `owner-fp-hf-endgame-check`, `hosted-container-exactw24-full-execution-check` and `hosted-validation-w25-trigger-red-evidence-check`, and rebuilt the lane-tier coverage/document.
4. **Revenue-field cascade.** The first canonical run failed because the freshly created local environment lacked pytest; this was environmental, not evidence. `uv sync --extra dev` installed the locked dev environment. The canonical runner then rebuilt rehearsal, deepening and execution artifacts and reached a fixed point with four builder invocations; the check reports zero problems.
5. **Provenance/paper cascade.** Decision renumbering made provenance outputs stale. `scripts/provenance_consistency.py build`, the arXiv downstream refresh, independent package verification and paper preflight regeneration were run in their required order. The arXiv package fixed point passes; no submission or upload occurred.
6. **Third-party readiness/proof cascade.** The heavy lane's updated wave-21 evidence matrix changed the readiness packet hash. Integration regenerated `THIRD_PARTY_REPLICATION_READINESS.json` and then `THIRD_PARTY_EXECUTION_PROOF.json` by their owning writers. This is still readiness/proof-contract evidence only, never third-party execution.
7. **Owner cascade.** Revenue/provenance changes made owner dossier byte-pins stale. The owner dossier, operator packet, external-evidence deepening and owner/FP/HF binder were regenerated in dependency order. All open owner states remain open.
8. **Audits and reconciliation.** The wave-19 and wave-24 audits were regenerated. Newly archived wave-25 red/evidence receipts made skip reconciliation stale; it was regenerated canonically and both skip reconciliation/profile checks pass.
9. **No frozen repair.** No conflict resolution touched frozen source, taxonomy, contract, agent instruction, pre-registration or sealed result input.

## Validation evidence at the integration head

The integration environment was bootstrapped with `uv sync --extra dev`; the local Python is 3.12.16. Earlier worker-phase use of sibling environments is not needed for the integration evidence below. The worktree was clean at `888beb69f653aeb1b3b4a30112df14af17df563c` before validation began. Companion raw outputs are preserved beside this report as `malha-integration-gates.log`, `malha-integration-targeted-pytest.log`, `malha-integration-five-regressions.log` and `malha-integration-lane-receipt-tail.log`; these are copies of operator logs, not committed project evidence artifacts.

### Exact wave-24 blocking-failure regression selection

The five verifier-named failing nodes were run exactly at the pushed integration head:

```sh
.venv/bin/python -m pytest -q tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it tests/test_thirdparty_execution_proof.py::test_check_cli_is_offline_green tests/test_thirdparty_execution_proof.py::test_committed_proof_contract_is_deterministic_and_never_execution_evidence tests/test_thirdparty_execution_proof.py::test_stale_or_overclaiming_committed_artifact_is_rejected tests/test_v22_missing_cells_quota.py::test_wait_within_the_bound_sleeps_once_until_the_later_bound_then_asks_once
# exit 0; five outcomes passed
```

### Selected generated/evidence pytest corpus

A 512-outcome selected pytest corpus covering the changed evidence machinery, generated fixed points, missing-cells repair, final-head machinery, lane-tier rules, audits, owner binder, hosted-evidence bindings, arXiv/provenance cascades, skip reconciliation and wave-17/release-CI lanes passed at the pushed head. The exact invocation was:

```sh
.venv/bin/python -m pytest -q tests/test_append_only_gate.py tests/test_decision_metadata.py tests/test_frozen_base.py tests/test_arxiv_manifest_fixedpoint.py tests/test_arxiv_package.py tests/test_paper_preflight.py tests/test_ci_validate.py tests/test_final_head_export.py tests/test_final_head_tests.py tests/test_final_head_transport.py tests/test_lane_check_tier.py tests/test_lane_closedwave_debt.py tests/test_lane_closedwave_readiness.py tests/test_repro_pool_evidence.py tests/test_repro_pool_container_readiness.py tests/test_thirdparty_execution_proof.py tests/test_thirdparty_w21_readiness.py tests/test_skip_reconciliation.py tests/test_skip_profile.py tests/test_provenance_consistency.py tests/test_revenue_field_cascade_fixedpoint.py tests/test_w17_candidate_push_endgame.py tests/test_w17_closure_resume_admission.py tests/test_w19_ready_verifier_audit.py tests/test_w21_verifier_integration_audit.py tests/test_w23_verifier_integration_audit.py tests/test_w24_verifier_integration_audit.py tests/test_owner_fp_hf_endgame.py tests/test_hosted_container_exactw24_full_execution.py tests/test_hosted_validation_w25_trigger_red_evidence.py tests/test_focused_command_manifest.py tests/test_integration_report_traceability.py tests/test_release_ci_openlayer_model.py tests/test_v22_missing_cells.py tests/test_v22_missing_cells_quota.py tests/test_publication_evidence_package.py tests/test_hf_builder_cascade.py
# exit 0; 512 outcomes passed
```

This is strong selected evidence, not the whole suite. Independently comparing the aggregate diff with the selection showed that **all 16 test files changed in the wave-25 integration range are included** in this selection; the extra selected files are cascade/gate coverage that did not themselves change. The current collection count at this head is **3,228 tests**.

### Receipt-tier member run

The member-running receipt tier was run at the exact pushed head, not merely the static rule check:

```sh
.venv/bin/python scripts/lane_check_tier.py run --tier receipt
# exit 0: 44 of 44 members as expected at 888beb69f653
```

This includes expected shut-by-design exits without treating them as failures. It writes nothing and is not whole-repository validation.

### Gates and generated fixed points

The final direct gate batch at the pushed head completed with exit 0 for every command in this list:

- `scripts/decision_metadata.py gate` — 339 entries, latest date first carried by D315, exit 0;
- `scripts/append_only_gate.py gate` — 3 records against 25 bases, 24 descending commits, 11 new headings, exit 0;
- `scripts/frozen_base.py gate` — 25 bases, 14 frozen/sealed paths identical, exit 0;
- `scripts/scrub_provider_ids.py --check`, `scripts/release_gate.py keys`, `scripts/release_gate.py privacy` — exit 0, 7,974 files and zero findings in each release scan;
- `scripts/lane_check_tier.py --check` — static rules current, no member run in this static mode;
- `scripts/thirdparty_w21_readiness.py check` and `scripts/thirdparty_execution_proof.py check` — current, no execution/attestation/third-party evidence;
- `results/ci/final_head_tests.py check` — wave 24 remains red, stored and disclosed in D327;
- `results/ci/final_head_export.py check` and `rehearse --check` — all eight bundles consistent and all rehearsal rows as expected, including the consistent red wave-23 hosted bundle;
- `scripts/revenue_field_cascade_fixedpoint.py check` — zero problems after canonical fixed-point rebuild;
- `scripts/provenance_consistency.py check` — zero problems;
- `scripts/arxiv_manifest_fixedpoint.py check`, `scripts/verify_arxiv_package.py --check` and `scripts/paper_preflight.py --check` — pass; 60 package files, package SHA-256 `60e88c036dc048f35d91c0535f7983c6e14373c63687699f77347eae19b12f6f`, 61 pages under pdfLaTeX and tectonic, 55 preflight passes and zero failures;
- `scripts/skip_reconciliation.py --check` and `scripts/skip_profile.py --check` — current; 42 declared sites;
- wave-19/wave-21/wave-23/wave-24 audit checks — current;
- focused-command and integration-report traceability controls — current;
- release-CI open-layer model — current while release ordering remains STALE/OPEN;
- wave-17 candidate/admission checks — current while wave 17 remains open;
- owner/FP/HF binder — current, with no decision/label/attestation/external evidence/upload/publication;
- hosted exact wave-24 full-pool container binding — current, 270/270 worlds matched, with all non-third-party boundaries explicit;
- trigger-commit red ordinary-validation binding — current and explicitly not green/container/wave-24/later evidence;
- reproduction evidence matrices/readiness — current; sample rows are never promoted to full-pool evidence;
- release-ordering invariants — pass, while `release_ordering.py status` and `check` exit 1 as expected because release ordering remains STALE/OPEN.

### Exact validation rerun

Hosted exact validation run `48049938119` of `888beb69f653aeb1b3b4a30112df14af17df563c` was triggered by the final push. At the report cutoff of **2026-12-08T11:46:07Z**, both hosted jobs (`fresh-clone` and `fresh-clone-tex`) were still in progress in their validation steps. **No terminal green or red claim is made.** A broad local pytest run of all 3,228 collected tests was also started at the same clean head; at the cutoff it had reached approximately 24% with no failure markers, but it is incomplete and therefore is not validation evidence. Two earlier broad local attempts were deliberately stopped after generated-cascade staleness was discovered and are diagnostic/interrupted evidence only, not validation.

## Wave-24 verifier numbered nonblocking findings

This table maps the wave-24 verifier's eleven numbered nonblocking findings exactly once. The first substantive cell is an exact source excerpt from the finding.

| # | exact prior-finding excerpt | wave-25 state | reading |
|---:|---|---|---|
| 1 | Release ordering remains STALE/OPEN because the CI receipt layer does not hold; exact-head evidence does not transfer slots or close a wave. | Still true. `release_ordering.py status` and `check` exit 1: index/preflight/cross-gzip/offline-proof hold only against ancestor source; CI does not hold because the preserved wave-16 slot bytes are stale/moved non-evidence. D333 only sharpens non-substitution semantics. | intentionally preserved |
| 2 | Wave 17 remains open and blocked before the first manually reviewed candidate push. | Still true. Remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`; D334 reobserves and sharpens the blocker but performs no candidate push. | intentionally preserved |
| 3 | Container reproduction debt remains substantial despite real sample progress: no full-pool hosted execution, third-party execution, independent-operator evidence, arbitrary-machine evidence or exact wave-23/24 container evidence. | Materially bounded progress: D336 adds exact wave-24 GitHub-hosted full-pool container execution, 270/270 worlds. The remainder remains absent: no third-party execution, independent-operator evidence, arbitrary-machine evidence or exact wave-23 container evidence, and no later-commit container evidence. | partial progress; core debt preserved |
| 4 | The wave-22 full-pool container receipt remains self-reported one-machine local evidence; D321 does not upgrade it. | Still true. Neither D321 nor D336 reattributes or upgrades the wave-22 local full-pool receipt. | intentionally preserved boundary |
| 5 | Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists. | Still true. D335 byte-pins and joins the open cascades: seven owner items undecided, external slots unfilled, attestations absent, FP review pre-label. | intentionally preserved; machinery improved |
| 6 | Release/HF artifacts intentionally name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; they are not exact-final-head publication evidence. | Still true. No upload/republication/owner act occurred; exact-final-head alignment remains a boundary artifact rather than publication evidence. | intentionally preserved |
| 7 | The ten accepted checkpoints overlap evidence-engineering/post-hoc work; they are not ten independent scientific measurements. | Still true for wave 25 as well. Several lanes repair overlapping validation/cascade surfaces; acceptance is integration ancestry and evidence hygiene, not independent scientific measurement. | honestly bounded |
| 8 | The wave-24 integration report's numbered nonblocking-finding mapping is misaligned with the wave-23 verifier report and fails the D324 validator as applied to that report. | Addressed as machinery and successor-report discipline. D328 corrects the validator/audit and embeds the corrected ten-row wave-23 mapping; D332 adds exact-excerpt and overlap controls. The external wave-24 report is not edited. This report carries a corrected mapping below. | addressed as reporting machinery; semantic adjudication remains human |
| 9 | The generated blank-line-at-EOF blemish in `results/repro/pool_env/execution_packet_w22/README.md` remains intentionally preserved; the wave-24 range also adds four disclosed trailing-whitespace lines in the privacy-normalized wave-23 report copy. | Still intentionally preserved. Integration did not rewrite generated historical bytes to cosmetic perfection; `git diff --check` on the wave-25 integration diff is clean. | preserved generated byte shape |
| 10 | The integration report still says “no broad local 3,140-test suite”; the current collected count is 3,184. | Corrected for this successor report: current collection at the pushed wave-25 head is 3,228 tests. No completed broad local suite is claimed unless explicitly stated above. | corrected count; validation boundary preserved |
| 11 | The local verifier reused the sibling Python environment rather than installing dependencies, matching the integrator's method. | Addressed in integration: the locked dev environment was installed with `uv sync --extra dev` and final local validation uses `.venv/bin/python` (Python 3.12.16). Some worker evidence necessarily came from sibling environments and is not reinterpreted as integration evidence. | addressed for integration-phase checks |

## Corrected wave-23 finding disposition required by wave-24 row 8

The wave-24 verifier's corrected mapping of the ten wave-23 nonblocking findings is preserved substantively here rather than misnumbered:

| # | wave-23 finding | wave-25 state |
|---:|---|---|
| 1 | Release ordering remains OPEN | Still STALE/OPEN; no release closure or receipt-slot transfer. |
| 2 | Wave 17 remains open | Still open and blocked before the first manually reviewed candidate push. |
| 3 | Container reproduction debt substantial | Exact wave-24 hosted full-pool evidence now exists, but third-party/independent/arbitrary-machine/exact wave-23/later-commit evidence remains absent. |
| 4 | Wave-22 full-pool container receipt remains self-reported one-machine local evidence | Still true; not upgraded. |
| 5 | Owner decisions/adjudication/attestations open | Still true; D335 organizes but does not decide. |
| 6 | Release/HF artifacts name ancestor source | Still true; no upload/republication. |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true and explicitly admitted. |
| 8 | Generated blank-line-at-EOF blemish in wave-22 execution packet | Still intentionally preserved. |
| 9 | Wave-23 report omitted finding 11 and exact focused commands | Machinery improved; this report gives exact test-selecting pytest commands and correct numbered mapping. |
| 10 | H5 artifact lacks top-level D306 decision | Already addressed in wave 24; owning checks still pass. |

## Explicitly open boundaries

1. Wave 24 remains red evidence at exact head `b19087098e62f84b787a640edf77c242f09b812b`; later repair does not erase that run.
2. Wave 17 remains open. No manually reviewed candidate push, fixed-point resumption or closure verification happened here.
3. Release ordering remains STALE/OPEN. No source/index refresh, receipt-slot credit, slot transfer or release closure is claimed.
4. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open.
5. Release/HF artifacts remain ancestor-source artifacts, not exact-final-head publication evidence; no upload or owner action occurred.
6. Exact wave-24 hosted full-pool container evidence is real but narrow: one GitHub-hosted runner, exact reproduction commit `b19087098e62f84b787a640edf77c242f09b812b`, network none, 270/270 worlds. It is not third-party, independent-operator, arbitrary-machine, exact wave-23, later-commit or whole-repository validation evidence.
7. The trigger-commit ordinary validation run preserved by D336 is red evidence only and is not evidence for the integration head.
8. No third-party execution, hosted independent replication or attestation evidence exists.
9. No green exact validation claim is made unless terminal hosted validation of `888beb69f653aeb1b3b4a30112df14af17df563c` is explicitly recorded as green above. Selected tests and receipt-tier member runs are not substitutes.
10. The accepted checkpoints are overlapping evidence-engineering improvements, not ten independent scientific measurements.

## Integration commits

Integration-specific commits after the worker merges:

| commit | purpose |
|---|---|
| `3356d492c33f844c0e4ada7cbfa1a5941ee3be3b` | renumber colliding wave-25 decisions, reconcile overlaps and rebuild direct cascades |
| `0210a2bab4626a89dd146756f366b17ddbaa22ac` | rebuild revenue/provenance/owner/audit/readiness generated cascades to fixed points |
| `3c6e1381bc31eb6b7662a793ca8735bbe855278d` | refresh the arXiv downstream paper cascade after provenance regeneration |
| `888beb69f653aeb1b3b4a30112df14af17df563c` | refresh skip reconciliation for newly archived wave-25 receipts; final pushed integration head |

The branch remote head was verified equal to `888beb69f653aeb1b3b4a30112df14af17df563c` after push.
