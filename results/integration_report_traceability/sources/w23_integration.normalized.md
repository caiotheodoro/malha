# wave-23 malha integration report

Date: 2026-12-07  
Integration branch: `hillclimb/w23-integrated-malha`  
Final pushed head: `811a912bd6594648034bf5be738e4c2973ff6bb4`  
Wave-22 base: `76a3876505b24e3b76c41c9696735d62ab21eb9f`  
Verifier input read first: `<normalized-home>/repos/hillclimb-notes/w22-reports/malha-verifier.md`

## Verdict

**Integrated and pushed: ten checkpoints accepted, zero rejected.** The final branch is 28 commits ahead of the wave-22 integrated head, including exactly 10 worker merge commits. The aggregate diff is 139 files changed, 15,442 insertions and 807 deletions. Every claimed worker head was independently compared with the remote ref and is an ancestor of the final head. Every commit in the range has author and committer `Caio Theodoro <[email-redacted]>`.

The frozen/sealed input diff is empty. Nothing under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION*.md`, `results/v2/` or `results/v22/` changed in the aggregate range. `docs/DECISIONS.md` is append-only relative to the wave-22 base: 977 insertions and zero deletions. New headings are D304-D314.

This is **not** wave closure, release closure, publication, upload, arXiv action, pull request, owner decision, human adjudication, attestation, third-party replication, or a wave-17 closure claim. No active CI receipt slot was transferred or overwritten. Release ordering at the final head is lawfully **OPEN**, not closed: index, preflight, cross-gzip and offline-proof hold; CI does not.

## Exact final-head validation boundary

No completed exact-head validation row exists for `811a912bd6594648034bf5be738e4c2973ff6bb4` at the time of writing. The open-layer probe reports exact-head evidence `absent`, no full rows, and no green exact-head evidence present. I did not run the full 3,079-test local suite: the wave-22 local run took about 43 minutes, and the integration instruction was to prioritize a sound committed/pushed integration rather than restart broad validation when time was already consumed by cascade repair. This absence is disclosed, not hidden.

The final push started hosted workflow run `47789911563` for exact head `811a912bd6594648034bf5be738e4c2973ff6bb4`. At the last observation it was `in_progress`, conclusion empty. It is **not evidence** yet. The earlier preservation-checkpoint push of intermediate commit `16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9` started run `47788221030`; that run was cancelled when the final push superseded it and is also not evidence.

By contrast, the wave-22 verifier's green evidence remains exact only for wave-22 head `76a3876505b24e3b76c41c9696735d62ab21eb9f`. It was preserved and never redescribed as wave-23 evidence.

## Accepted checkpoints

The merge order and integrated decision allocation are:

| # | merge commit | worker head | lane | decision | integration assessment |
|---|---|---|---|---|---|
| 1 | `24f78e3d8` | `63f4473e6c92248b89b4daa299e05f6052d811d0` | `wave17-closure-lawful-endgame` | D304 | Accepted. Reobserved wave 17 still at red open head `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`; sharpened the exact-candidate/non-substitution blocker without pushing the wave-17 ref or claiming closure. |
| 2 | `4c8079a63` | `fca9a682172f376d82d7c10b086c676bea0cf175` | `release-ci-openlayer-receipt-repair` | D305 | Accepted. Split exact-head evidence scope, five-axis receipt credit and slot-transfer permission; the live final probe still refuses transfer. |
| 3 | `e462891dd` | `89e7ac7de69447be5ea1636e10c24d4739e24259` | `scientific-measurement-depth-continuation` | D306 | Accepted. Machine-only post-hoc H5 measurement-depth decomposition; it moves no registered point, interval, verdict or scientific status. |
| 4 | `34f6b28e1` | `fa4715fddfeb349add678dde582288ced3495c95` | `wave16-exacthead-localrow-provenance-recovery` | D307 | Accepted. Closes the original wave-16 local-row recovery question as unrecoverable non-evidence while keeping exact-head local evidence absent; no backfill. |
| 5 | `f89456a71` | `66a9cbba1e66ce5c2750b211e9e0f438a94b65e5` | `release-hf-exactfinalhead-artifact-alignment` | D308 | Accepted. Historical alignment evidence for the wave-22 final head/source relationship; no upload or exact-final-head publication claim. |
| 6 | `c9722bfec` | `40616244275ccdaadf9502dce41ba86604bc3a25` | `fp-adjudication-operationalization-blindworkflow` | D309 | Accepted. Executable blind-labeling workflow, import validation, lock rehearsal, cascade preview and owner packet; no human label, origin guess or adjudication exists. |
| 7 | `c539062db` | `2427b747ab2d96bd864dc78290c2f232ecf68470` | `HEAVY_ALLOWED-container-fullpool-currenthead-evidence` | D310 | Accepted. Real bounded local full-pool container receipt for exact wave-22 head: 270/270 regenerated worlds match, network `none`, two Docker CPUs/workers; tightly scoped and never promoted to hosted/third-party/later-head evidence. The valid branch uses a hyphen because the requested literal branch name contained a space and was not a valid git ref. |
| 8 | `e0bafa49b` | `d2847b69cb4d9d0be3daf2684a4dd0e4250a0474` | `hosted-container-replication-workflow-readiness` | D311 | Accepted. Pinned read-only GitHub intake evidence: manual container workflow registration absent in the pinned observation; no hosted execution claimed. |
| 9 | `d06d72082` | `e3b7b809dfbd747e1dc9467a760434fe37632d79` | `thirdparty-replication-packet-execution-proof` | D312 | Accepted. Deterministic proof contract plus synthetic scratch rehearsal of capture/intake mechanics; no external party, attestation or replication evidence. |
| 10 | `56ccd8482` | `3df0b82c666b11ec38f2ffad95a8a16d8118c9b8` | `lane-aggregation-lawful-experiment-reduction` | D313 | Accepted. Moves genuinely suite-covered checks out of worker-only closed-wave debt, repairs live debt scanning, and preserves the negative closed-wave experiment result. |

These are substantive evidence-engineering/post-hoc checkpoints. They are not ten independent scientific measurements.

## Evaluation of the checkpoints

I inspected each branch's diff against the exact wave-22 base before merging. The common pattern was:

- every branch merged cleanly into the same base conceptually but most wrote colliding lane-local D304 decision entries;
- no branch touched the frozen/sealed paths;
- no branch invented human labels, third-party attestations, hosted executions, owner decisions or closure evidence;
- the high-risk lanes were the evidence-cascade lanes, because generated artifacts overlap and must be regenerated by owning programs rather than concatenated;
- the reproduction lanes were explicit about scope and non-substitution, so their evidence was valuable precisely because it did not overclaim.

No checkpoint was rejected. The principal integration risk was not scientific overclaiming; it was mechanical inconsistency from ten independent writers updating the same generated lane-tier, decision, provenance and release artifacts. That risk was handled by regeneration and gates, not by trusting merged bytes.

## Decision-collision and conflict repair

Every worker wrote its entry as D304. I reconstructed `docs/DECISIONS.md` as the exact wave-22 base text plus the ten lane entries, renumbered in merge order as D304-D313, plus integration entry D314. Canonical line locations in the final file are:

- D304 `wave17-closure-lawful-endgame`, `docs/DECISIONS.md:22443`;
- D305 `release-ci-openlayer-receipt-repair`, `:22520`;
- D306 `scientific-measurement-depth-continuation`, `:22620`;
- D307 `wave16-exacthead-localrow-provenance-recovery`, `:22725`;
- D308 `release-hf-exactfinalhead-artifact-alignment`, `:22805`;
- D309 `fp-adjudication-operationalization-blindworkflow`, `:22911`;
- D310 `container-fullpool-currenthead-evidence`, `:22999`;
- D311 `hosted-container-replication-workflow-readiness`, `:23103`;
- D312 `thirdparty-replication-packet-execution-proof`, `:23175`;
- D313 `lane-aggregation-lawful-experiment-reduction`, `:23289`;
- D314 integration boundary, `:23360`.

The wave-17 lane legitimately keeps D304. References in lane-specific scripts, tests, artifacts, Makefile rows, lane-tier rows and reproduction-runbook rows were moved to the canonical numbers. Generated artifacts were then regenerated or byte-checked by their owning programs.

Specific conflict repairs:

1. `docs/DECISIONS.md`: ten colliding append-only entries preserved under unique numbers; no base entry edited.
2. `Makefile`: unioned the new hosted-intake, wave-22 reproduction, third-party-proof and blind-workflow targets rather than choosing one side.
3. `docs/REPRO_POOL_RUNBOOK.md`: unioned additive reproduction rows and assigned D310/D311/D312 correctly; final relevant rows are at `docs/REPRO_POOL_RUNBOOK.md:112-116`, with deeper sections at `:301`, `:410` and `:433`.
4. `scripts/lane_check_tier.py`: unioned all new table rows and worker justifications, preserved the D313 suite placement repairs, and corrected one conflict-introduced tuple/parenthesis defect in `_own_path`. Final row examples are `scripts/lane_check_tier.py:234-264` and `:386-398`; worker justifications are `:619-669`.
5. `results/lane_check_tier/PROBE.json`: first assembled as a union of worker probe rows, then lawfully refreshed only the seven stale focused rows under the repository's Python 3.12 environment. It is not represented as a fresh full probe of every row at the integration head.
6. `docs/LANE_CHECK_TIER.md`, `results/lane_check_tier/COVERAGE.json` and `TARGETS_AT_BASE.json`: regenerated by `scripts/lane_check_tier.py build`, not hand-written.
7. `tests/test_lane_check_tier.py`: small integration wiring completion at `tests/test_lane_check_tier.py:143-161`: the blind-workflow rehearsal check is included in the covered-strong-check accounting because the merged fp lane added it after D313's expected set was written. This tightened the test to the actual merged design; it did not weaken a gate.

## Generated-evidence propagation

The integration did not copy generated bytes as validation. The sequence actually performed was:

1. merged the ten checkpoints;
2. renumbered decisions and regenerated lane-tier evidence;
3. regenerated release-CI open-layer, exact-finalhead-alignment, provenance and wave-19 audit artifacts;
4. regenerated the wave-22 container, hosted-intake, third-party-proof and blind-workflow artifacts through their owning scripts;
5. repaired the revenue cascade in the prescribed order: rehearsal, deepening, execution, cascade; final fixed-point check reports zero problems;
6. refreshed the arXiv manifest/PDF fixed point and paper preflight; preflight is 55 pass, 0 fail, 11 non-gating observations;
7. committed source evidence at `ff47424db0b703f8fad47f864426ba9cdaf36010`;
8. rebuilt both release indexes from that source commit with `make release-refresh` (commit `398e737e5`);
9. refreshed paper preflight for those indexes (commit `16d9ff64b`);
10. ran `scripts/hf_builder_cascade.py run`; cross-gzip and offline proof reached fixed point (commit `b41c03a28` after amend);
11. reran the HF dry plan after the preservation push made the source commit reachable; it reports remote state `not_started`, zero blockers, credentials absent and nothing uploaded (commit `cae42a77d`);
12. rebuilt publication evidence, owner dossier, operator packet, external-evidence deepening and exact-finalhead alignment evidence (commit `811a912bd`);
13. verified revenue, owner, operator, external evidence and publication evidence all remained current simultaneously, so no source-moving revenue iteration was needed after the proof layer.

A system checkpoint intervention pushed intermediate commit `16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9` while the offline-proof cascade was actively running. That was a preservation checkpoint only, not validation or final integration. The final push was a fast-forward from that intermediate head to `811a912bd6594648034bf5be738e4c2973ff6bb4`.

## Validation and gates

All thirty-one final gate commands in `/tmp/final-gates.sh` exited 0. The salient final results are:

- frozen gate: passed against 23 bases and 14 frozen/sealed paths; wave-22 base exactly `76a3876505b2`;
- append-only gate: passed; 28 commits descending from wave 22 and 11 new decision headings;
- decision metadata gate: passed; 316 entries; latest date 2026-12-07;
- privacy/key-shape/hygiene gate: passed over 7,890 files, zero findings;
- `make lint`: passed;
- provenance gate: passed; prereg-v3 owner surfaces remain `no_push` / awaiting owner decision;
- lane-tier static gate: passed; 161 targets: 40 receipt tier, 9 closed-head tier, 1 existing gate, 16 suite, 95 worker-only;
- release-CI open-layer model check: passed;
- receipt index check: passed;
- final-head-tests archive check: passed; historical red rows for waves 10, 17, 18, 20 and 21 remain stored and disclosed;
- wave-16 export tracking check: passed; state `CLOSED_AS_NON_EVIDENCE`, with zero local rows and no backfill;
- skip reconciliation: passed, 42 declared sites;
- wave-19 audit and wave-21 hostile audit: current;
- revenue-field cascade fixed point: zero problems;
- arXiv manifest fixed point: pass;
- paper preflight: 55 pass, 0 fail, 11 non-gating observations;
- HF builder cascade: current fixed point;
- publication evidence package: integrity ok, no upload, credential or owner decision;
- owner dossier/operator/external deepening: current, no decision made;
- exact-finalhead alignment evidence: current, no validation/upload/owner claim;
- wave-17 admission/endgame checks: pass and remain blocked before the first candidate push;
- reproduction evidence matrix checks: pass for w16/w17/w20/w21/w22;
- wave-22 container evidence check: pass; 270/270 matches, prior wave-21 sample remains sample-only, hosted/third-party absent;
- hosted dispatch intake check: pass; pinned registration absent, readiness only;
- third-party execution proof and wave-21 readiness checks: pass; no execution/attestation claimed;
- post-hoc H5 measurement-depth artifact: current;
- closed-wave readiness/activation: current; no experiment ran or was promoted.

Focused pytest evidence at the final tree consisted of three selections:

- merged-lane evidence tests: 98 passed;
- lane-check-tier tests: 25 passed;
- owner/revenue/arXiv/paper cascade tests: 79 passed.

Total focused tests: **202 passed, 0 failed**. This is not a substitute for the missing broad exact-head suite.

## Release-order and open-layer state at the pushed head

`uv run python scripts/release_ordering.py status` exits 1 as expected and reports **OPEN** at HEAD `811a912bd659`, source commit `ff47424db0b7`:

- index holds;
- preflight holds;
- cross-gzip holds;
- offline-proof holds;
- CI does not hold.

The CI failures are the known stale/moved archived wave-16 bytes in the active receipt slots. Those bytes were preserved exactly. I did not run `make ci-receipt`, did not fetch or install replacement receipts, did not transfer slots and did not write a closure record.

The final open-layer probe says:

- open wave is `w17`;
- collecting exact-head validation without slot transfer would be lawful evidence advancement;
- `transfer_active_slot` is unlawful/false because wave-17 fixed-point admission and the owning fixed-point slot step are absent;
- resuming wave-17 fixed-point closure is blocked by `wave17_branch_at_fixedpoint_candidate`;
- claiming wave-21 closure is forbidden;
- exact-head evidence for the integration head is absent.

This matches the wave-22 verifier's boundary: exact hosted green evidence for wave 22 was real integration evidence, not wave/release closure and not portable to wave 23.

## Wave-22 verifier nonblocking findings: wave-23 state

| # | wave-22 residual | wave-23 state |
|---|---|---|
| 1 | Wave-17 closure open | Still open and blocked before the first reviewed candidate push. D304 deepened machine-visible non-substitution evidence. No wave-17 ref moved. |
| 2 | Release-order CI closure open | Still open. At the wave-23 head all pre-CI layers now hold; CI still fails on the preserved stale/moved wave-16 slot bytes. D305 strengthens non-substitution and credit semantics. |
| 3 | Container reproduction debt substantial | Materially deepened but not closed. D310 adds exact wave-22-head local full-pool evidence (270/270); D311 shows no registered manual hosted route in the pinned intake; D312 is synthetic machinery only. Hosted, third-party and other-machine evidence remain absent. |
| 4 | Lane aggregation incomplete | Improved. Final coverage has 95 worker-only rows, but only 5 are checks: 4 covered-strong-check rows and exactly 1 (`slot-handover-rehearsal-check`) awaiting a lawful closed experiment. No experiment ran. |
| 5 | Original wave-16 exact-head local row absent | Provenance question is closed as unrecoverable non-evidence by D307, but exact-head local evidence remains absent. No row was fabricated or backfilled. |
| 6 | Owner decisions open | Still open. D309 operationalizes blind workflow machinery; final owner dossier/operator/external evidence are current and still record no owner decision or attestation. |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true. D314 states this explicitly. |
| 8 | Release artifacts name an ancestor source commit | Still a boundary. D308 separates wave-22 source alignment from exact-final-head publication evidence; the wave-23 release layering again names source commit `ff47424db0b7`, not the layer commits. |
| 9 | Prior verifier single-branch provenance limitation | Not a tree defect. Final provenance gate passes in this clone. |
| 10 | No broad local green receipt after repair | For wave 22 this was materially addressed by exact hosted green evidence. For wave 23 it is again absent: only focused tests/static gates exist locally and the hosted exact-head run is still in progress. |

## Hygiene and known blemishes

- Working tree at the final pushed head is clean.
- Remote head verified by `git ls-remote` as exactly `811a912bd6594648034bf5be738e4c2973ff6bb4`.
- No pull request was opened.
- No tag, release object, upload, credential use, arXiv action or owner action was performed.
- Targeted added-diff scan found no real token/private-key/AI-attribution shapes; the only match was a detector regex literal in source.
- `git diff --check` over the full wave range reports the known generated blank line at EOF in `results/repro/pool_env/execution_packet_w22/README.md:15`. The worker documented that this byte shape is required by the deterministic packet generator; I did not hand-edit generated evidence to satisfy whitespace cosmetics.
- Historical `docs/DECISIONS.md` contains old diff3 base-marker lines inherited from earlier history. They are outside the wave-23 additions and were not edited.

## What remains open

- Wave 17 remains blocked before the first manually reviewed exact-candidate push; integration must use an exact checkout whose HEAD is the candidate when/if that lawful step is ever performed.
- Release CI closure remains open; active receipt slots were not transferred.
- Exact wave-23 validation is absent at report time; hosted run `47789911563` is in progress and must be harvested only after terminal completion.
- Hosted container execution, third-party replication and other-machine evidence remain absent.
- Human false-positive adjudication remains untouched; no labels exist.
- Owner decisions, owner attestations, uploads, publication, tags and arXiv submission remain owner actions.
- The sole closed-wave experiment debt remains `slot-handover-rehearsal-check`; no lawful current-byte pair exists.
- Registered scientific readings did not move.

## Final branch operations

Final push:

```text
16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9..811a912bd6594648034bf5be738e4c2973ff6bb4 \
  HEAD -> hillclimb/w23-integrated-malha
```

Remote verification after push:

```text
811a912bd6594648034bf5be738e4c2973ff6bb4 refs/heads/hillclimb/w23-integrated-malha
```

The remote preservation head `16d9ff64b4a98ad42d10660b6637c3e42fb3c0b9` was verified as an ancestor before the final fast-forward push. No force push was used.
