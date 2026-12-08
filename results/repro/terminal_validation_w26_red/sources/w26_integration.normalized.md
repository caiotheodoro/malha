# malha wave-26 integration report

## Verdict and pushed head

**Integration pushed; scientific boundaries remain open.** The pushed integration head is:

- branch: `hillclimb/w26-integrated-malha`
- head: `537ea1fefc3de9433682fb43659dba851e30799f`
- base: `hillclimb/w25-integrated-malha` at `888beb69f653aeb1b3b4a30112df14af17df563c`
- accepted worker checkpoints: **10**
- rejected worker checkpoints: **0**

The wave-25 terminal state used as input is not the old cutoff-pending state: hosted validation run `48049938119` of exact wave-25 head `888beb69f653aeb1b3b4a30112df14af17df563c` completed successfully and is terminal green in both hosted tiers. Its machine-readable binding is `results/repro/terminal_validation_w25_green/TERMINAL_GREEN_VALIDATION_BINDING.json`. That evidence is exact evidence for the wave-25 head only; it does not transfer to the wave-26 descendant.

No wave-17 closure, release closure, owner decision, human adjudication, external attestation, third-party or independent-operator replication, Hugging Face upload, tag, publication, arXiv submission or pull request is claimed. The GitHub push printed the standard automatic create-pull-request hint; remote observation showed zero open pull requests. No pull request was created.

## Wave-25 verifier report read first

I read `<normalized-home>/repos/hillclimb-notes/w25-reports/malha-verifier.md` before merging. Its verdict was ready for the wave-25 integrated head, not closure of the program. Its decisive evidence was terminal green hosted run `48049938119` at exact wave-25 head `888beb69f653aeb1b3b4a30112df14af17df563c`: 3,226 passed and 2 skipped in the extended tier, 3,228 passed and 0 skipped in the full tier, with both receipt byte sets preserved and independently checked by the verifier.

The verifier's final-head closure duty was explicit: the wave-25 integration is independently ready with exact hosted validation green in both tiers, while wave-17/release ordering/owner/external/adjudication/container-third-party/HF publication boundaries remain open. This integration therefore deepened residuals and evidence packaging without claiming closure, publication, owner decisions or independent replication.

The eleven numbered nonblocking findings were treated as the primary residuals. Their wave-26 dispositions are mapped exactly below.

## Base, topology and frozen compliance

Base branch: `hillclimb/w25-integrated-malha` at `888beb69f653aeb1b3b4a30112df14af17df563c`.

Recomputed at the pushed head:

- range size: **44 commits**, including **10 merge commits**;
- aggregate diff: **152 files changed, 30,020 insertions, 311 deletions**;
- `docs/DECISIONS.md`: **994 insertions, 0 deletions**, with **13 new headings** (`D338`-`D350`);
- every one of the ten remote wave-26 worker heads is an ancestor of `HEAD`;
- every range author and committer is `Caio Theodoro <[email-redacted]>`;
- no AI-attribution trailer was found in range commit messages;
- aggregate frozen-path diff count is **zero** under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` and `results/v22/`;
- `results/provenance/frozen_bases.json` is an append-only advance to the wave-25 base row;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`;
- remote tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`; the only GitHub release object remains the pre-existing draft for `v2.1-corrected-artifacts`;
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remained at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`, when observed.

The first worker was merged explicitly rather than fast-forwarded only because the integration branch did not exist locally before merging; ancestry, not merge-commit shape, was the acceptance test. All ten merge commits have the corresponding worker head as second parent.

## Checkpoint adjudication

| checkpoint in merge order | head | decision after renumbering | integration judgment |
|---|---:|---:|---|
| `malha-releaseci-receiptlayer-staleopen-endgame` | `176737b689cf463267a1678e185bff55db28e6ae` | D338 | **Accepted.** Byte-binds terminal green wave-25 exact-head validation while preserving the stale/open CI receipt layer. It explicitly refuses slot transfer, release closure and wave closure. |
| `malha-wave17-closure-lawful-endgame` | `ca2f2bae5a1cc7d95fc604af2d3d50a48eb9ca41` | D339 | **Accepted.** Sharpens the machine-visible wave-17 blocker and excludes substitution by wave-22 through wave-25 descendants. It does not push the candidate or resume the fixed point. |
| `malha-terminalgreen-integration-report-cascade-update` | `332a35f7dd488af77d2a074c9999eca24264834a` | D340 | **Accepted.** Stores terminal green evidence and adds the successor-document lint so later reports cannot present the original cutoff-pending wave-25 report state as current. |
| `malha-hf-exactfinalhead-releasealignment-endgame` | `cdc18eb74e541a5a9c6b9f2e2d968b3d15834167` | D341 | **Accepted.** Refreshes exact-final-head alignment and provenance after terminal green wave-25 validation while keeping release/HF artifacts ancestor-source artifacts and non-publication evidence. |
| `malha-HEAVY_ALLOWED-container-exactw25-fullpool-reproduction` | `fb157f0012f07fa0b068882ce767b070c9552fc9` | D342 | **Accepted with strict boundaries.** The most substantive new reproduction evidence: a GitHub-hosted exact wave-25 full-pool container run, 270/270 worlds matching, network `none`, on one hosted runner. It is not third-party, independent-operator, arbitrary-machine, exact wave-26, later-commit or whole-repository validation evidence. |
| `malha-thirdparty-independentoperator-evidence-packet-endgame` | `8c9a428cb108144988e3473c4a36b2a6b969b247` | D343 | **Accepted.** Adds a machine-checkable future external-replication packet format, custody controls and consequence controls. It performs no execution and fills no evidence slot. Integration later reconciled its worker-base negative state with the sibling wave-25 container receipt under D350. |
| `malha-owner-fp-externaldecision-evidence-endgame` | `8beae30e6482a509c9d24c4ff923a44608251523` | D344 | **Accepted.** Adds executable owner-action, blind-adjudication and human-packet admission barriers with negative controls. Every owner decision, label, attestation and external slot remains absent. |
| `malha-d336-triggerred-jobaware-field-repair` | `bc3455644fea6ca3179a814c0f1b359b5939e31e` | D345 | **Accepted.** Repairs the misleading trigger-red legacy field into job-aware schema/2 classifications without changing the red verdict or evidence bytes. |
| `malha-adversarial-w25-ready-verifier-integration-audit` | `f54d828a0fef0364e8b81d514513d0fa5b39c3b6` | D346 | **Accepted.** Durable hostile audit of the wave-25 ready verdict, terminal-green evidence, accepted-lane overlap and residual boundaries. It exposes and corrects the job-aware misclassification and keeps the audit machine-current. |
| `malha-arxiv-preflight-observation-scientificpackaging-endgame` | `c13ab0dc7ba5c47abd928a9f3ccf3095d9092e39` | D347-D348 | **Accepted.** Repairs the real Type 3-font package defect, triages preflight observations and advances frozen-base bookkeeping without moving frozen content. No arXiv submission or upload occurred. |

No checkpoint was rejected. Acceptance is a judgment that each checkpoint is validated, bounded and nonconflicting after integration repair; it is **not** a claim of ten independent scientific measurements.

## DECISIONS collision repair

Nine workers independently appended one post-hoc entry numbered D338; the arXiv lane appended D338 and D339. Integration preserved all entries and renumbered them in merge order:

| final number | lane |
|---:|---|
| D338 | `malha-releaseci-receiptlayer-staleopen-endgame` |
| D339 | `malha-wave17-closure-lawful-endgame` |
| D340 | `malha-terminalgreen-integration-report-cascade-update` |
| D341 | `malha-hf-exactfinalhead-releasealignment-endgame` |
| D342 | `malha-HEAVY_ALLOWED-container-exactw25-fullpool-reproduction` |
| D343 | `malha-thirdparty-independentoperator-evidence-packet-endgame` |
| D344 | `malha-owner-fp-externaldecision-evidence-endgame` |
| D345 | `malha-d336-triggerred-jobaware-field-repair` |
| D346 | `malha-adversarial-w25-ready-verifier-integration-audit` |
| D347 | `malha-arxiv-preflight-observation-scientificpackaging-endgame` |
| D348 | the same arXiv lane's frozen-base bookkeeping entry |
| D349 | wave-26 integration entry |
| D350 | wave-26 integration addendum for sibling-evidence reconciliation |

Lane-owned script, test, document, Makefile and generated-artifact references moved with their lane number. No wave-25-or-earlier entry was renumbered or edited. D350 was appended rather than rewriting worker entry D343 after the sibling-evidence conflict was discovered.

## Conflict and cascade resolution

The important integration choices were:

1. **Trigger-red schema conflict.** The narrow repair lane introduced schema `malha-hosted-validation-w25-trigger-red/2`; the adversarial lane still expected schema/1 while adding stronger audit/final-head machinery. Integration kept schema/2 and the stronger adversarial machinery, adapted `scripts/w25_ready_verifier_integration_audit.py` to the renamed job-aware fields, repaired its lint defects, and updated tests. Run `48030398149` is now classified `success_with_job_detail_not_stored`; it is not misnamed “not green” and is not promoted into validation evidence.
2. **External-replication negative-state conflict.** The third-party packet worker was correct at its worker base when it said no exact wave-25-head container receipt was tracked, but the sibling heavy lane added exactly such a receipt. Integration did not hide the contradiction or edit the historical worker entry. It changed the generated external-replication binder to classify the wave-25 row as bounded-positive GitHub-control-plane one-machine evidence, still false for third-party execution, independent-operator execution, arbitrary-machine execution, later-commit evidence and whole-repository validation. D350 documents this reconciliation.
3. **Generated artifacts.** Merge-time union/theirs choices were only collision staging. Owning programs regenerated the revenue cascade, provenance outputs, paper PDFs, arXiv manifest/package, preflight outputs, owner dossier/operator/deepening artifacts, owner/FP/HF binder, owner execution barrier, third-party readiness/proof, external-replication endgame, skip reconciliation and audit artifacts. Generated bytes were not hand-edited to hide staleness.
4. **Lane-tier machinery.** Probe/coverage rows from multiple lanes were merged. Targeted probes were rerun for changed wave-26 check programs before static lane-tier validation. The static rule check reports 178 targets: 47 receipt-tier, 5 closed-head-tier, 1 existing gate, 19 suite and 106 worker-only rows.
5. **Revenue fixed point.** An initial canonical run correctly refused to rehearse a dirty integration state. After the renumbering/reconciliation commit, `scripts/revenue_field_cascade_fixedpoint.py` ran its builder chain to a fixed point; its check reports zero problems.
6. **Provenance/paper fixed point.** Decision renumbering and D350 made provenance and paper outputs stale. `scripts/provenance_consistency.py build` and `scripts/arxiv_manifest_fixedpoint.py refresh` were run in the required order, followed by `build-report` and `scripts/paper_preflight.py`. Preflight is 56 pass, 0 fail, 10 non-gating observations. No arXiv action occurred.
7. **Owner/external cascades.** The owner dossier, operator packet, external deepening, owner/FP/HF binder, owner execution barrier, wave-21 readiness, third-party execution proof, external-replication endgame, skip reconciliation and wave-25 audit were rebuilt in dependency order and their checks pass.
8. **Wave-18 repair binding.** The first broad local pytest run exposed one genuine stale downstream artifact: `results/ci/closure_endgame/w18_repair/W18_REPAIR_ENDGAME.json` still pinned the pre-repair hash of the stored wave-18 final-head rendering. The owning program regenerated it; the stored red evidence bytes themselves were not rewritten. This repair is commit `580d92d3d`.
9. **Pre-registration v3 closure embedding.** The broad suite exposed a second genuine downstream consequence of the figure/font repair: three historical blobs in the recorded `prereg-v3` closure were previously resolved by byte-identical current-tree files, and the figure/script changes broke that archive resolution path. Integration reconstructed the recorded tag only in a scratch bare repository, reran the canonical export, embedded those three historical blobs, and pushed nothing. Because the owner package, execution pack, certificate, consolidated packet, dossier and owner/FP barriers hash-pin that closure cascade, the canonical chain `prereg_v3_proof.py verify --write`, `prereg_v3_owner_package.py build --write`, `prereg_v3_execution_pack.py build --write`, `prereg_v3_execution_certificate.py build --write`, `prereg_v3_owner_packet.py build --write` and the owner dossier/binder/barrier builders was rerun. The tag itself was not created or moved on the remote; the push verdict remains `owner_waiver_required` and the packet state remains `no_push`/`awaiting_owner_decision`.
10. **No gate weakening and no frozen repair.** No test expectation was weakened to force green, no receipt was overwritten, no frozen source/taxonomy/contract/agent/pre-registration file moved and no sealed result input changed.

## Validation evidence at the integration head

This subsection separates terminal evidence from cutoff status. Nothing red, cancelled or still running is treated as green.

### Exact-head checks that are terminal and positive

At exact integration head `537ea1fefc3de9433682fb43659dba851e30799f` (content-tree hash outside `results/ci/`: `8dc5d1072087b0d4c0bc66d71ca1d5155d3d8fa15cb214f957006519241d6420`):

- focused wave-26 affected-surface pytest battery: **348 tests collected; exit 0**;
- receipt tier: **47 of 47 members as expected at `537ea1fefc3d`**, including the owner dossier, owner/FP barriers, external-replication endgame, exact wave-25 hosted container evidence, third-party readiness/proof, publication evidence package, h5 wording and seed/fp machinery; owner-only stages still exit 2 by design and are counted as correctly shut;
- static lane-tier rules: **178 targets** wired and held (`47` receipt-tier, `5` closed-head-tier, `1` existing gate, `19` suite, `106` worker-only);
- decision metadata gate: pass, 352 entries, 13 new headings in the integration range;
- append-only gate: pass, 3 records against 26 frozen bases, 44 commits read, 13 new headings checked;
- frozen-base gate: pass, 14 paths plus sealed inputs, zero frozen diff;
- aggregate `git diff --check`: pass;
- provider-id scrub, key-shape gate, privacy gate and ruff over `src tests scripts`: pass;
- provenance consistency: pass;
- arXiv manifest fixed point: pass;
- exact final-head `make arxiv-check`: pass; committed package equals the manifest (**60 files**, package SHA-256 `ad17ee714d82832cf91a7ea711294a0454836615a69b90080a1a737272512045`, 61 pages under both engines);
- exact final-head `make paper-preflight-check`: pass, **56 pass, 0 fail, 10 non-gating observations**;
- successor-report terminal-green wording lint (`terminalgreen_validation_cascade.py validate-doc`) against this report: pass, with no stale wave-25 pending-state line and no closure overclaim;
- wave-25 ready verifier/integration audit: committed outputs current;
- prereg-v3 proof, owner package, execution pack, execution certificate, owner packet, owner decision dossier, operator evidence packet, external-evidence deepening, owner/FP/HF endgame and owner execution barrier checks: all pass while preserving `no_push` / `awaiting_owner_decision`;
- revenue cascade fixed point: pass with zero problems;
- release-ordering probe: **STALE/OPEN as intended** (`status` and `check` exit 1; index/preflight/cross-gzip/offline-proof hold only against ancestor source);
- wave-17 candidate-push scan/check: check passes and the first unheld admission precondition remains `wave17_branch_at_fixedpoint_candidate`.

### Broad and hosted validation at the report cutoff

The exact-head broad local pytest command `.venv/bin/python -m pytest -q -x` was started only after the final commit `537ea1fefc3de9433682fb43659dba851e30799f` was pushed and the tree was clean. It had reached 74% of the collected 3,290 tests without a failure when it was deliberately stopped as a duplicate of the already-running broader hosted validation at the 2026-12-08T17:21Z report cutoff. Because it did not terminate, it is **not** terminal validation evidence and no pass claim is made from it.

The exact-head hosted `repro` run is `48109241008` for `537ea1fefc3de9433682fb43659dba851e30799f`. Its first `fresh-clone` (extended-tier) attempt failed before validation during bootstrap: the micromamba 2.10.0 download returned HTTP 500 at 2026-12-08T16:44:25Z, the archive was truncated, no validation receipt was written and no project test ran. That infrastructure-red attempt is disclosed rather than erased; the downloaded job log copy used during integration has SHA-256 `6f9e41f3e792445223cb09cc86641adf6cf5237a99e7cf844034f882c11b590c`. The `fresh-clone-tex` full-tier job bootstrapped successfully and its validation step was still in progress at the 2026-12-08T17:21Z report cutoff. A rerun of the failed extended job cannot be started until the containing workflow run terminates. Therefore **no terminal exact-wave-26 hosted green claim is made**. Earlier hosted runs for superseded integration commits `f2254c0cd`, `580d92d3d` and `394e912f6` were cancelled by concurrency when repair commits were pushed; none is final validation evidence.

This cutoff state is not hidden: the integration carries strong exact-head narrow/receipt evidence, but broad terminal evidence was not available at the cutoff. It is a validation limitation, not closure evidence.


## Wave-25 verifier numbered nonblocking findings

| # | wave-25 verifier numbered nonblocking finding | wave-26 integration state | reading |
|---:|---|---|---|
| 1 | Release ordering remains STALE/OPEN because the CI receipt layer does not hold; exact-head green validation does not transfer slots or close a wave. | Still true at the wave-26 head: `release_ordering.py status` and `check` exit 1; index/preflight/cross-gzip/offline-proof hold only against ancestor source and the CI receipt layer does not hold. | intentionally preserved |
| 2 | Wave 17 remains open and blocked before the first manually reviewed candidate push. | Still true: remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`; the first unheld admission precondition is still `wave17_branch_at_fixedpoint_candidate`, and D339 explicitly refuses descendant substitution. | intentionally preserved |
| 3 | Container reproduction debt remains substantial despite real progress: there is still no third-party execution, independent-operator evidence, arbitrary-machine evidence, exact wave-23 container evidence or later-commit/wave-25 container evidence. | Materially narrowed but not closed: exact wave-25 GitHub-hosted full-pool container evidence now exists at `888beb69f653aeb1b3b4a30112df14af17df563c`, 270/270 worlds on one runner. Third-party, independent-operator, arbitrary-machine, exact wave-23 and exact wave-26 container evidence remain absent. | partial progress; core debt preserved |
| 4 | The wave-22 full-pool container receipt remains self-reported one-machine local evidence; D336 does not upgrade it. | Still true: the wave-22 full-pool row remains repository-local one-machine evidence and is not upgraded by the wave-24 or wave-25 hosted rows. | intentionally preserved boundary |
| 5 | Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists. | Still true: the integrated owner binder records seven owner items open, 24 external slots unfilled and 22 required attestations unsupplied; D344 adds admission barriers only. | intentionally preserved; machinery improved |
| 6 | Release/HF artifacts intentionally name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; they are not exact-final-head publication evidence. | Still true: release/HF artifacts name ancestor source `ff47424db0b703f8fad47f864426ba9cdaf36010`; D341 binds exact-final-head alignment but does not upload, republish or make publication evidence. | intentionally preserved |
| 7 | The ten accepted checkpoints overlap evidence-engineering/post-hoc work; they are not ten independent scientific measurements. | Still true for wave 26: acceptance is justified, but the lanes overlap in lane-tier rows, probe/coverage artifacts, Makefile rows, frozen-base bookkeeping, paper/arXiv cascade outputs and trigger-red semantics; they are not orthogonal scientific measurements. | honestly bounded |
| 8 | The historical generated blank-line-at-EOF/trailing-whitespace blemishes remain intentionally preserved byte shape. This is cosmetic debt, not evidence fabrication. | Still true: historical generated byte shape was not rewritten; the wave-26 aggregate diff itself is `git diff --check` clean. | cosmetic debt preserved |
| 9 | The D336 trigger-red binding carries the inherited field `other_runs_of_the_commit_not_green: [48030398149]` even though run `48030398149` is the successful container workflow. The cause is visible in the intake machinery: non-pinned runs are stored with empty job arrays (`results/ci/final_head_tests.py:515-517`), while `run_green` requires a non-empty jobs array (`results/ci/final_head_tests.py:455-458`), and the field is copied into the binding (`scripts/hosted_validation_w25_trigger_red_evidence.py:138`). In this instance the pinned ordinary validation run is independently red, so the verdict is unaffected and the misclassification is conservative, but the field name is misleading for a successful non-validation workflow and should be renamed or made job-aware in successor work. | Addressed: schema `malha-hosted-validation-w25-trigger-red/2` replaces the legacy field with job-aware classifications; run `48030398149` is `success_with_job_detail_not_stored`, not “not green”, and the ordinary red verdict is unchanged. | addressed without changing evidence |
| 10 | The integration report remains a cutoff report that says exact validation was pending. That was accurate at 2026-12-08T11:46:07Z, but any successor readiness or closure document must use the terminal green run `48049938119` rather than repeat the pending state. | Addressed in this successor report: wave-25 run `48049938119` is treated as terminal green at exact head `888beb69f653aeb1b3b4a30112df14af17df563c`, with `results/repro/terminal_validation_w25_green/TERMINAL_GREEN_VALIDATION_BINDING.json` cited; the original cutoff-pending state is historical only. | addressed as successor reporting |
| 11 | The arXiv package is byte-reproducible and preflight passes, but preflight still reports 11 non-gating observations, including generated unused macros, Type 3 fonts and hyphen/minus typography in generated tables. These do not block the package or this integration. | Partially addressed: the Type 3 font defect is repaired and preflight now passes with 56 pass, 0 fail and 10 non-gating observations instead of 11; unused macros, hyphen/minus typography and other nongating debt remain explicit. | partial progress; nonblocking debt preserved |


## Scientific and operational boundaries

The following boundaries are deliberately still open:

- wave 17 is open and blocked before the first manually reviewed candidate push; the required fixedpoint candidate is `5afbd59db9a6447e36a65735417397c73a844b92`, while the remote ref remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`;
- release ordering is STALE/OPEN because the CI receipt layer does not hold;
- exact wave-25 hosted container evidence is positive but bounded one-runner GitHub-control-plane evidence; exact wave-26 container reproduction is absent;
- no third-party execution, independent-operator execution or arbitrary-machine execution is present;
- the wave-22 full-pool container receipt remains self-reported local one-machine evidence;
- seven owner items, 24 external evidence slots and 22 required attestations remain open/unfilled/unsupplied;
- release/HF artifacts remain ancestor-source artifacts and are not exact-final-head publication evidence;
- no human false-positive adjudication label, owner decision, attestation, upload, tag, publication, arXiv submission or pull request exists;
- the accepted checkpoints overlap evidence engineering and post-hoc packaging work; they are not independent scientific measurements;
- historical generated whitespace blemishes remain preserved byte shape;
- arXiv preflight still has ten non-gating observations even though the Type 3-font defect is repaired.

## Bottom line

**Integration pushed.** The wave-26 head `537ea1fefc3de9433682fb43659dba851e30799f` integrates ten validated bounded checkpoints, is frozen-compliant, decision-append-only, privacy-clean and scientifically conservative. It materially improves exact wave-25 terminal-green bookkeeping, wave-17 blocker precision, exact wave-25 hosted container evidence, external-replication packet controls, owner-action barrier machinery, trigger-red classification, adversarial audit durability and arXiv package quality. It does not close wave 17, release ordering, owner/adjudication/external-evidence debt, third-party/independent replication debt, publication or arXiv boundaries.
