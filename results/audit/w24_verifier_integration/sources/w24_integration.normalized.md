# malha wave-24 integration report

## Verdict and pushed head

**Integrated and pushed:** `hillclimb/w24-integrated-malha` at
`b19087098e62f84b787a640edf77c242f09b812b`.

The integration accepts **10 of 10 inspectable worker checkpoints**. It does
**not** claim wave-17 closure, release closure, container reproduction closure,
owner/HF/upload closure, human adjudication, or exact green validation. The
exact wave-23 head `811a912bd6594648034bf5be738e4c2973ff6bb4` remains preserved
terminal red evidence. This integration repairs the two locally reproduced
wave-23 blocking defects and starts exact validation of the repaired head, but
it does not rewrite wave 23 as green.

Remote state after push:

- `hillclimb/w23-integrated-malha`: `811a912bd6594648034bf5be738e4c2973ff6bb4`
- `hillclimb/w24-integrated-malha`: `b19087098e62f84b787a640edf77c242f09b812b`
- `hillclimb/w17-integrated-malha`: `f1caac4fde598019c4f8f1ccfe5b17b289c3f495` (unchanged)

No pull request, tag, upload, arXiv action, owner decision, attestation or
publication action was created.

## Base, topology and frozen compliance

The integration branch was created from `origin/hillclimb/w23-integrated-malha`
at `811a912bd6594648034bf5be738e4c2973ff6bb4`. The final range contains **29
commits**, **10 merge commits**, and an aggregate diff of **123 files changed,
14,199 insertions and 1,308 deletions**. Every one of the ten supplied worker
heads is an ancestor of the integration head and is the second parent of its
merge commit. Every range author and committer is
`Caio Theodoro <[email-redacted]>`.

The final frozen gate passes against 24 bases and 14 frozen/sealed paths. The
aggregate diff is empty under `src/`, `taxonomy.json`, `CONTRACTS.md`,
`AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` and `results/v22/`.
`docs/DECISIONS.md` and `results/provenance/frozen_bases.json` remain pure
appends under the append-only gate.

## Checkpoint adjudication

| # | worker checkpoint | decision in integrated log | adjudication |
|---|---|---:|---|
| 1 | `d307-closurescope-generated-cascade-repair` at `943d86f5f8fd0f1ceaa9babafb51784eda37825e` | D315 | **Accepted.** Reproduced the exact stale-scope failure first, regenerated the closure scope through its owner, made stale renderings fail, preserved the red pin and added negative controls. The suite reclassification is justified by changed program bytes; old experiment rows remain superseded evidence only. Lane-tier conflicts were rebuilt and affected probe rows were rerun. |
| 2 | `d313-laneclosedwave-classification-contradiction-repair` at `61f33bc773c7e5e7256f2edf96fa910b33cfa4ef` | D316 | **Accepted.** The repair is evidence-based rather than a weakening: the pinned wave-17 record remains historical non-applicability, the slot rehearsal remains worker-only awaiting a lawful experiment, and the revenue cascade is suite coverage of the same check. Integration kept this stronger test form and added the hostile audit's wording controls. |
| 3 | `exacthead-hosted-red-validation-endgame` at `e89397e720eb05da5fcc3cdc3aaf6f23716d05a7` | D317-D318 | **Accepted.** The terminal hosted red run is stored byte-for-byte with receipt hashes matching the verifier report; no red row is hidden. D318's lane-time revenue-cascade staleness disclosure is preserved as history, and integration subsequently ran the canonical fixed-point regeneration. |
| 4 | `wave17-closure-lawful-endgame` at `ccb516b4e69e29f0a67691f3e150d4507cf5d18d` | D319 | **Accepted.** It reobserved the still-red wave-17 remote head, sharpened candidate non-substitution, and explicitly closes nothing. No wave branch was moved. |
| 5 | `release-ci-openlayer-receipt-repair` at `d61c5f2c5f0c9a07016d6df545d3132587935b65` | D320 | **Accepted.** Schema v3 correctly prevents tracked exact-head export bundles from masquerading as clone-local gate rows, slot credit, release closure or wave-17 tail evidence. The wave-23 red bundle remains visible. |
| 6 | `HEAVY_ALLOWED-container-hosted-thirdparty-reproduction` at `49a31652fbfe63c5bad2cd01f37a1e9ebc08269d` | D321 | **Accepted.** The GitHub-hosted sample is tightly bounded: exact worker commit, one hosted runner, network none, sample scope only, 12/12 sampled worlds. It is not full-pool, third-party, independent-operator, other-machine, wave-23-exact or later-commit evidence. The workflow is confined to the worker branch and an explicit commit-message token, so pushing the integration branch does not execute it. |
| 7 | `release-hf-source-ff474-exactfinalhead-alignment` at `b41882e280e4b02f9235054273b00d65d52c1bff` | D322 | **Accepted.** It adds exact cascade evidence about the immutable wave-23 head while preserving the ancestor-source/non-exact-publication boundary. No upload or owner action is implied. |
| 8 | `fp-adjudication-humanpacket-operationalization` at `5476abbcd0f777f5299d711fdc9d0d42ed19713c` | D323 | **Accepted.** Hash-only custody, access and rehearsal machinery deepens operational readiness without labels, judgments, adjudications or owner decisions. Lane-tier rows were renumbered and the verify row was reprobed after its program bytes changed. |
| 9 | `reporting-traceability-measurement-discipline-repair` at `c5e23fb3bff648c04c135f3988f3614b1034b8e7` | D324 | **Accepted.** Missing numbered-finding mappings and exact focused-command omissions become machine-refused reporting defects; the unavailable original command lines are not backfilled. The H5 artifact carries its owning D306 decision explicitly. |
| 10 | `adversarial-w23-verifier-integration-audit` at `f37229fc3717272286d768283c8003f398b6b865` | D325 | **Accepted.** The hostile audit independently reproduces the two wave-23 defects, stores portable red evidence, repairs generated/test cascades and preserves owner/validation/reproduction boundaries. It overlaps checkpoints 1-3 but adds the machine-checked audit and broad cascade refresh. |

No branch was rejected. The checkpoints are overlapping evidence-engineering and
post-hoc analysis work, not ten independent scientific measurements; D326 says
this explicitly.

## DECISIONS collision repair

Every worker used D315, and the exact-head lane also used D316. Integration
renumbered the post-hoc entries in merge order:

- D315 — closure-scope cascade repair
- D316 — closed-wave classification repair
- D317 — wave-23 red-evidence archiving
- D318 — exact-head lane frozen-base/revenue-cascade staleness disclosure
- D319 — wave-17 lawful endgame
- D320 — release-CI open-layer receipt repair
- D321 — hosted container sample evidence
- D322 — release/HF exact-final-head alignment
- D323 — human-packet operationalization
- D324 — reporting traceability and measurement discipline
- D325 — hostile wave-23 verifier/integration audit
- D326 — wave-24 integration entry

Lane-owned constants, tests, generated artifacts, lane-tier rows and runbook
references were renumbered consistently. Renumbering did not alter any finding.
The decision metadata gate reports 328 entries and exits 0; the append-only
gate reports 12 new headings and exits 0.

## Conflict and cascade resolution

The important integration repairs were:

1. **Decision log.** Because every worker branch was a pure append after D314,
   the integrated log was reconstructed as the wave-23 byte prefix plus the
   renumbered lane sections; no earlier entry was edited.
2. **Lane tier.** The probe record was first unioned from worker rows, then
   integration ran focused probes for the eight checks whose program bytes were
   changed by renumbering/merge resolution:
   `repro-pool-evidence-check`, `repro-pool-container-readiness-check`,
   `repro-pool-w20-currenthead-evidence-check`,
   `repro-pool-w21-currenthead-evidence-check`,
   `hosted-container-dispatch-intake-check`,
   `repro-pool-w22-currenthead-evidence-check`,
   `hosted-container-push-execution-check`, and
   `fp-adjudication-humanpacket-ops-verify`. Each exited 0 and opened zero files
   under `results/ci/`. The coverage artifacts were rebuilt by
   `scripts/lane_check_tier.py build`; this is not represented as a fresh full
   probe of all rows.
3. **Red final-head evidence.** Both the exact-head lane and the adversarial
   lane stored the same hosted run/receipts. Integration retained one coherent
   later observation set and the stronger exact two-failure test, while changing
   the pin's disclosure number to D317. No uploaded receipt byte was altered.
4. **Closed-wave debt.** Integration kept the stronger D316 test and the D325
   generated record wording. The audit's semantic control was broadened to
   recognize either equivalent variable form of the same suite/worker
   assertions; it still requires current generated bytes, correct placement,
   stored red evidence and frozen compliance.
5. **H5 measurement depth.** The merge duplicated the same top-level
   `decision: D306` key in the generator. Integration removed only the duplicate
   key; ownership and meaning did not change.
6. **Generated cascades.** The lane-tier, closure-scope, closed-wave-debt,
   release-open-layer, hosted-container, reproduction-matrix/readiness,
   exact-final-head alignment, human-packet, traceability, H5, w17/w19/w21/w23
   audit, revenue-field fixed-point, owner-dossier/operator/external-evidence,
   provenance, paper PDF/arXiv manifest and paper-preflight cascades were
   rebuilt or checked by their owning programs.

After the first push, one remaining cascade input check exposed a stale hash in
`results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json`.
The owning program `scripts/thirdparty_w21_readiness.py write` regenerated it,
its check passed, and commit `b19087098e62f84b787a640edf77c242f09b812b` was
pushed. This is why the final validation run is the later run named below.

## Validation evidence at the integration head

Unless otherwise stated, commands were run in
`<normalized-home>/repos/w24-shared-work/malha-integrator` with the reused read-only
sibling environment `<normalized-home>/repos/malha/.venv`; no dependencies were
installed.

### Gates and static checks that passed

```bash
<normalized-home>/repos/malha/.venv/bin/ruff check src tests scripts
# exit 0: All checks passed!

<normalized-home>/repos/malha/.venv/bin/python scripts/decision_metadata.py gate
# exit 0: 328 entries; latest date 2026-12-08 first carried by D315

<normalized-home>/repos/malha/.venv/bin/python scripts/append_only_gate.py gate
# exit 0: 3 records against 24 bases; 28 commits descending from wave 23;
# 12 new decision headings checked

<normalized-home>/repos/malha/.venv/bin/python scripts/frozen_base.py gate
# exit 0: 24 bases, 14 frozen/sealed paths identical, including wave-23 head

<normalized-home>/repos/malha/.venv/bin/python scripts/scrub_provider_ids.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/release_gate.py keys
<normalized-home>/repos/malha/.venv/bin/python scripts/release_gate.py privacy
# all exit 0; key-shape/privacy scan reported 7,932 files and zero findings
```

The full provenance chain also passed component by component:

```bash
<normalized-home>/repos/malha/.venv/bin/python scripts/release_gate.py tags --check
<normalized-home>/repos/malha/.venv/bin/python scripts/provenance_consistency.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_proof.py verify --check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_remote_anchor.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_closure.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_owner_package.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_execution_pack.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_execution_certificate.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/prereg_v3_owner_packet.py check
# all exit 0; owner surfaces remain no_push / awaiting owner decision
```

`git diff --check HEAD^ HEAD` exits 0 for the final commit. A range-wide
`git diff --check` reports four trailing-whitespace lines only in
`results/integration_report_traceability/sources/w23_integration.normalized.md`;
those lines are part of the preserved privacy-normalized evidence copy of the
external wave-23 integration report and were not silently rewritten.

### Focused tests

```bash
<normalized-home>/repos/malha/.venv/bin/python -m pytest -q \
  tests/test_final_head_transport.py \
  tests/test_lane_closedwave_debt.py \
  tests/test_final_head_tests.py \
  tests/test_release_ci_openlayer_model.py \
  tests/test_hosted_container_push_execution.py \
  tests/test_release_exact_finalhead_alignment.py \
  tests/test_fp_adjudication_humanpacket_ops.py \
  tests/test_integration_report_traceability.py \
  tests/test_posthoc_h5_measurement_depth.py \
  tests/test_w23_verifier_integration_audit.py \
  tests/test_w17_candidate_push_endgame.py
# exit 0; pytest output shows 125/125 test outcomes passed
```

`tests/test_lane_check_tier.py` was started separately after the probe repair.
The independent static gate `scripts/lane_check_tier.py --check` passed; see the
lane-tier test note below.

### Generated-artifact, cascade and evidence checks that passed

```bash
<normalized-home>/repos/malha/.venv/bin/python scripts/lane_check_tier.py --check
# exit 0: 168 targets: 42 receipt_tier, 7 closed_head_tier, 1 existing_gate,
# 18 suite, 100 worker_only; no member run

<normalized-home>/repos/malha/.venv/bin/python results/ci/final_head_tests.py check
# exit 0: w23 RED, stored and disclosed in D317; run 47789911563 of 811a912bd659

<normalized-home>/repos/malha/.venv/bin/python results/ci/final_head_transport.py check
<normalized-home>/repos/malha/.venv/bin/python results/ci/final_head_transport.py scope --check
# both exit 0; 3 pinned observations hold and the closure-scope rendering is current

<normalized-home>/repos/malha/.venv/bin/python scripts/lane_closedwave_debt.py check
# exit 0; pinned wave-17 non-applicability record current, no target run/promoted

<normalized-home>/repos/malha/.venv/bin/python results/ci/release_ci_openlayer_model.py check
<normalized-home>/repos/malha/.venv/bin/python results/ci/receipt_index.py --check
# both exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/w17_candidate_push_endgame.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/w17_closure_resume_admission.py check
# both exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/hosted_container_push_execution.py check
# exit 0; exact-commit hosted sample binding current, 12/12 worlds, never full-pool/third-party

<normalized-home>/repos/malha/.venv/bin/python scripts/repro_pool_evidence.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/repro_pool_container_readiness.py check
# both exit 0; sample rows are not full-pool reproduction

<normalized-home>/repos/malha/.venv/bin/python scripts/release_exact_finalhead_alignment.py check
# exit 0; no upload, owner action or validation claim

<normalized-home>/repos/malha/.venv/bin/python scripts/fp_adjudication_humanpacket_ops.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/fp_adjudication_humanpacket_ops.py verify
# both exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/integration_report_traceability.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/posthoc_h5_measurement_depth.py --check
# both exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/w19_ready_verifier_audit.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/w21_verifier_integration_audit.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/w23_verifier_integration_audit.py check
# all exit 0 after canonical regeneration

<normalized-home>/repos/malha/.venv/bin/python scripts/revenue_field_cascade_fixedpoint.py check
# exit 0: zero problems after `run` reached a fixed point with 3 builder invocations

<normalized-home>/repos/malha/.venv/bin/python scripts/owner_decision_execution_dossier.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/owner_operator_evidence_packet.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/owner_external_evidence_deepening.py --check
# all exit 0; seven owner items remain exact and undecided

<normalized-home>/repos/malha/.venv/bin/python scripts/provenance_consistency.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/arxiv_manifest_fixedpoint.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/paper_preflight.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/hf_builder_cascade.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/publication_evidence_package.py check --current
<normalized-home>/repos/malha/.venv/bin/python scripts/release_ordering.py invariants
# all exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/training_claim_gate.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/claim_readability_audit.py --check
<normalized-home>/repos/malha/.venv/bin/python scripts/release_record_ledger.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/h5_first_read_wording.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/h5_wording_qualification.py check
# all exit 0

<normalized-home>/repos/malha/.venv/bin/python scripts/skip_reconciliation.py --check
# exit 0: 42 sites declared; archive rendering current

<normalized-home>/repos/malha/.venv/bin/python results/ci/final_head_export_tracking.py check
<normalized-home>/repos/malha/.venv/bin/python results/ci/final_head_export.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/lane_closedwave_readiness.py check
<normalized-home>/repos/malha/.venv/bin/python scripts/lane_closedwave_activation.py check
# all exit 0; wave 16 remains CLOSED_AS_NON_EVIDENCE with zero local rows,
# consistent tracked bundles hold, and no lane experiment is run or promoted
```

`scripts/arxiv_manifest_fixedpoint.py refresh` rebuilt the two paper PDFs and
ran the independent package verifier/manifest writer in dependency order before
those bytes were committed. `scripts/paper_preflight.py` then wrote a report with
**55 pass, 0 fail, 11 non-gating observations**.

### Exact validation rerun

Pushing the integration branch triggered the hosted `repro` validation of exactly
the pushed head:

- run: `48014244814`
- URL: `https://github.com/caiotheodoro/malha/actions/runs/48014244814`
- head SHA: `b19087098e62f84b787a640edf77c242f09b812b`
- observed state at report time: `in_progress`, created `2026-12-08T07:51:24Z`

An earlier push of intermediate commit `5380829f67b82567001cb843520e6e3043940917`
started run `48013301519`; one cascade input was then found stale, repaired and
pushed as the final head, so that earlier run is evidence only about the
intermediate commit and is not a validation claim for the final head.

This is the required exact-head validation rerun, but its terminal result was
**not yet available and is not claimed**. No broad local 3,140-test suite was
run to completion on the heavily shared 8-core VM; that absence is disclosed
rather than replaced by focused evidence. The preserved wave-23 red receipts are
not evidence for this head.

### Lane-tier test note

After the focused probe repair, the lane-tier test file was run separately:

```bash
<normalized-home>/repos/malha/.venv/bin/python -m pytest -q tests/test_lane_check_tier.py
# exit 0; pytest output shows 25/25 test outcomes passed
```

The first combined invocation was stopped only because it duplicated the same
expensive git-byte census while the static lane-tier gate was being established;
the final separate run completed and passed. The independent static gate also
passed, as listed above.

## Wave-23 verifier numbered nonblocking findings

| # | wave-23 state at this integration head | reading |
|---|---|---|
| 1 | Release ordering is still not closed. `scripts/release_ordering.py status` exits 1 and reports STALE/OPEN machinery: index, preflight, cross-gzip and offline-proof layers hold only against their ancestor source; CI does not hold because the preserved wave-16 slot bytes are stale/moved non-evidence. | intentionally preserved; no slot transfer |
| 2 | Wave 17 remains open. The remote head is still `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`, not fixed-point candidate `5afbd59db9a6447e36a65735417397c73a844b92`. | intentionally preserved; evidence deepened |
| 3 | Container reproduction debt remains substantial. D321 adds one GitHub-hosted exact-worker-commit sample row, but exact wave-23/24 container execution, full-pool hosted execution, third-party execution and arbitrary-machine evidence remain absent. | bounded progress; core debt preserved |
| 4 | Lane aggregation remains incomplete. The integrated table now classifies 168 targets: 42 receipt, 7 closed-head, 1 existing gate, 18 suite and 100 worker-only. Only six worker-only rows are checks, five covered-strong and one awaiting lawful experiment. | real partial improvement, not closure |
| 5 | The original wave-16 exact-head local row remains absent as unrecoverable non-evidence. The D307 cascade omission that made this blocking is repaired: the closure scope now renders all three pins. | honest negative closure repaired; absence preserved |
| 6 | Owner decisions remain open. D323 adds custody/runbook machinery only; no person labeled or adjudicated anything and no owner decision exists. | intentionally preserved; machinery improved |
| 7 | Checkpoints still overlap evidence work rather than orthogonal science. D326 states this explicitly. | honestly bounded |
| 8 | Release/HF artifacts still name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; D322 adds exact wave-23 cascade evidence but no byte-exact final-head republication. | clarified; boundary remains |
| 9 | The prior verifier's single-branch provenance limitation is not present here: this clone has the public refs and the provenance consistency check reports zero problems. | verification coverage improved |
| 10 | Broad green validation after repair is not yet evidence. Exact hosted validation of the repaired pushed head has been started and is in progress; no local broad green receipt exists in this report. | still open / pending terminal evidence |
| 11 | Provenance consistency passes with zero problems. The wave-23 integration report's omission of this finding is now machine-disclosed by D324 rather than silently corrected. | apparently addressed/obsolete; reporting omission disclosed |

## Explicitly open boundaries

- The exact wave-23 integrated head is red, not green.
- Exact validation of the wave-24 head is in progress hosted and has no terminal
  verdict in this report.
- Wave 17 remains blocked/open; no candidate push was made.
- Release ordering is stale/open; no release refresh, closure, tag or upload was
  performed.
- Hosted container evidence remains sample-scope and one-runner only; full-pool,
  third-party, independent-operator and exact wave-23/24 container evidence are
  absent.
- Owner decisions, human false-positive adjudication, external attestations,
  Hugging Face upload, GitHub release action and arXiv submission remain open.
- No registered result, H5 reading, release state, wave closure or reproduction
  debt moved.

## Integration commits

Logical commit series after the wave-23 base:

1. ten merge commits, one for each accepted worker branch;
2. `49c421de9` — decision renumbering, probe/cascade repair and generated artifact rebuilds;
3. `a0acf8f9c` — paper PDF and arXiv downstream byte refresh;
4. `5380829f6` — paper preflight refresh;
5. `b19087098` — wave-21 third-party readiness cascade input refresh.

The worktree was clean at the pushed head.
