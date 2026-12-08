# malha wave-22 integration — independent verifier report

## Verdict: ready

**Ready as an integration, not as a wave closure, release closure, publication or owner action.** The pushed branch is real and exactly at the claimed head, descends directly from the wave-21 integrated head, contains all ten accepted wave-22 worker heads, and is frozen-file/sealed-input clean. The two wave-21 blocking generated-artifact defects are honestly repaired rather than erased: the wave-21 exact-head red run is stored and disclosed as red evidence, while skip reconciliation and the wave-19 audit now pass their owning fixed-point gates.

The decisive change since the integration report was written is positive: hosted run `47751901044` of exact final head `76a3876505b24e3b76c41c9696735d62ab21eb9f` has now **completed success**. I harvested both uploaded validation receipts rather than trusting the integration report or the machine-local row. The full TeX tier collected 3,079 tests and recorded **3,079 passed, 0 failed, 0 errors, 0 skipped**; all 15 receipt steps passed, including `arxiv_check` and `paper_preflight_check`. The extended tier also passed all steps, with 3,077 passed and 2 environment-skipped PDF-text tests. This is exact-head hosted green evidence. It still does **not** transfer the open receipt slots or close release ordering.

I found no blocking defect.

## Scope, clone hygiene and harvesting

`<normalized-home>/repos/w22-shared-work/malha-verifier` did not exist before this verification. There were no interrupted verifier logs or processes to harvest. I created a fresh clone of `hillclimb/w22-integrated-malha` there, fetched the public hillclimb branch/tag refs needed by provenance inspection, made no tracked edit, commit, push, tag, pull request, upload, publication, arXiv action, owner decision or adjudication, and finished with `git status` clean at `76a3876505b24e3b76c41c9696735d62ab21eb9f`.

Before broad work I checked the shared VM: an unrelated contabench validation pytest was already consuming CPU. I therefore serialized the malha checks and did not restart the already-completed exact local full suite or the already-running hosted validation. I harvested those instead:

- the integrator clone's machine-local row and JUnit at `<normalized-home>/repos/w22-shared-work/malha-integrator/.git/final-head-tests/76a3876505b24e3b76c41c9696735d62ab21eb9f.{jsonl,junit.xml}`; and
- the completed GitHub run, job logs and uploaded validation receipts for run `47751901044`.

Verifier logs are under the verifier clone's `.git/verifier-logs/`; scratch worlds are under `.git/verifier-scratch/`.

## Branch, base, lanes and frozen compliance

Independently recomputed:

- `git ls-remote origin refs/heads/hillclimb/w22-integrated-malha` equals local `HEAD`: `76a3876505b24e3b76c41c9696735d62ab21eb9f`.
- Remote wave 21 remains `16671503b1ac61336ab27584fafa1973010d8dcc`; `git merge-base HEAD 16671503b1ac...` is exactly that wave-21 head.
- The wave-22 range has **70 commits**, **10 merge commits**, and by my recomputation **121 files changed, 22,982 insertions and 577 deletions**.
- Exactly ten remote worker branches matching the ten accepted lane names exist. Every worker head is an ancestor of the integrated head; the second parent of each merge commit is the corresponding remote worker head.
- Every range commit has author and committer `Caio Theodoro <[email-redacted]>`; no AI-attribution trailer was found.
- `docs/DECISIONS.md` has **876 insertions and zero deletions**. New headings are D292-D303; D303 explicitly frames the wave as ten evidence-engineering checkpoints and requires generated consequences to be rebuilt by owning programs (`docs/DECISIONS.md:22381`).

The frozen/sealed diff is empty. There are zero wave-22 changes under `src/`, `taxonomy.json`, `CONTRACTS.md`, `AGENTS.md`, `PRE-REGISTRATION.md`, `PRE-REGISTRATION-V2.md`, `PRE-REGISTRATION-V3.md`, `results/v2/` and `results/v22/`. My `make frozen-gate` run passed against 22 bases and 14 frozen/sealed paths; it also passed the append-only and decision-metadata gates. The new post-hoc artifacts are outside the sealed result directories and are labelled post hoc.

One small reporting mismatch: the integration report's line 10 says 22,987 insertions and 582 deletions; repeated independent `git diff --shortstat` and summed `--numstat` both give 22,982 insertions and 577 deletions at the exact pushed head. This is a five-line transcription/staleness mismatch in the integration report, not a tree or validation defect.

## Exact final-head validation, independently harvested

Direct GitHub API reads at verification time show exactly one run of the final head:

- run `47751901044`, workflow `repro`, branch `hillclimb/w22-integrated-malha`, head `76a3876505b24e3b76c41c9696735d62ab21eb9f`, `status=completed`, `conclusion=success`, created `2026-12-07T04:49:09Z`, updated `2026-12-07T05:45:55Z`;
- `fresh-clone`: completed success at `2026-12-07T05:34:48Z`;
- `fresh-clone-tex`: completed success at `2026-12-07T05:45:54Z`.

I downloaded both artifacts and compared their receipt hashes with the row constructed by the repository's own observer:

- extended receipt SHA-256 `0d424e02acd903d86943efb3b31dcc28c85050d948b057a8ca2d3e0681255842`: commit exact, tier `extended`, all 13 steps passed, JUnit 3,079 tests / 0 failures / 0 errors / 2 skipped;
- full receipt SHA-256 `3e3c329baf9937c8edfc1a469e1ecc42d10a6fc930848355275711eb447bd7bf`: commit exact, tier `full`, all 15 steps passed, JUnit 3,079 tests / 3,079 passed / 0 failures / 0 errors / 0 skipped;
- both receipts name content-tree hash `f62bb39a031b9f47e03976bf51b0c26c342761ec24fdb6610b8968bd045d13b9`, with the tree clean before and after and no files changed by validation.

The two extended-tier skips are only the two `tests.test_h5_wording_qualification` PDF-text tests skipped for lack of `pdftotext` on that runner. They run in the full TeX tier, and I also ran that file locally: **24 passed**.

After the run finished I ran the repository's observer, `uv run python results/ci/final_head_tests.py observe`. It exited 0 and recorded a hosted green row whose two tiers match the artifacts above. `uv run python results/ci/final_head_tests.py gate` then exited 0: the last full row of exactly `76a3876505b2` is green and the tree is that commit. The gate itself correctly notes two boundaries (`results/ci/final_head_tests.py:364`, `:380`):

1. no slot receipt at HEAD is about these contents, so collection count was compared with nothing; and
2. rows in a clone's git directory are taken as written; a hosted row can be reread from the run it names, while a local row cannot.

I also harvested the integrator's local row. It is internally consistent: exact commit, exact tree `8115184978051afcb493f7ac2549ba4b60d98297` (the same as `HEAD^{tree}`), exit 0, 2,571 seconds, clean before/after, 3,079 collected/passed and 0 skipped; the JUnit beside it has 3,079 cases and no failure/error/skip elements. That supports the integration report's local-run claim, but it remains self-reported machine-local evidence. The completed hosted run is the strong independent evidence.

Most importantly, exact-head green is not release closure. The open-layer model explicitly says stored exact-head validation rows do not write active receipt slots or `RELEASE_CLOSURE.json` (`results/ci/release_ci_openlayer/MODEL.json:641-642`) and green hosted evidence is not a wave record (`.../MODEL.json:650`).

## Gates and reproducibility checks independently rerun

All of the following were run in the fresh verifier clone and exited 0 unless explicitly noted:

- `make lint`
- `make frozen-gate`
- `make append-only-gate`
- `make decision-metadata-gate`
- `make privacy-gate` — 7,835 files, zero findings
- `make provenance-gate` — provenance consistency zero problems; owner/prereg-v3 surfaces remain `no_push` / awaiting owner decision
- `make skip-reconcile-check` — 42 declared sites, archive rendering current
- `make w19-ready-verifier-audit-check` — current
- `uv run python scripts/w21_verifier_integration_audit.py check` — current hostile audit
- `uv run python scripts/revenue_field_cascade_fixedpoint.py check` — zero problems
- `uv run python scripts/arxiv_manifest_fixedpoint.py check` — pass
- `make paper-preflight-check` — 55 pass, 0 fail, 11 non-gating observations
- `uv run python scripts/hf_builder_cascade.py check` — current fixed point
- `make hf-cross-gzip-check`
- `make hf-offline-proof-check`
- `make hf-readiness` — 17 holds, zero lagging/stale/failing/not-checked; nothing built, contacted or uploaded
- `uv run python scripts/publication_evidence_package.py check --current` — current; no upload, credential or owner decision
- `uv run python scripts/owner_decision_execution_dossier.py --check` — current; seven owner items exact; no decision made
- `uv run python scripts/owner_operator_evidence_packet.py --check` — ok
- `uv run python scripts/owner_external_evidence_deepening.py --check` — ok
- `make lane-check-tier-check` — 146 targets: 36 receipt, 9 closed-head, 1 existing gate, 13 suite, 87 worker-only
- `make release-order-check`
- `make final-head-tests-check` — wave 20 and wave 21 remain red, stored and disclosed; no red evidence rewritten
- `make final-head-export-tracking-check` — the wave-16 local-row absence remains open and shown
- `uv run python scripts/repro_pool_w21_currenthead_evidence.py check` — exact wave-21-head local sample container evidence bound; full-pool/hosted/third-party evidence absent

`uv run python scripts/release_ordering.py status` exited 1 as expected and reported **OPEN**, not STALE: source `cc53a855bb9b`; index, preflight, cross-gzip and offline-proof hold; CI does not. The CI reasons are the known stale/moved wave-16 bytes in the active receipt slots. This is lawful open debt, not concealed staleness.

Targeted local tests:

- merged-lane/fixed-point selection: **280 passed in 195.34 seconds**;
- owner/revenue repair selection: **60 passed in 18.58 seconds**;
- `tests/test_h5_wording_qualification.py`: **24 passed**.

Artifact reproducibility checks:

- `make arxiv-check` passed: 60 files, package SHA-256 `fbc65540da7e2baf58b3fba12459cda91b358f5da805fc229ef78cc85066d86e`, 61 pages under pdfLaTeX and 61 under tectonic;
- two independent `uv run malha generate --seed 42` trees were byte-identical under `diff -qr`, and `uv run malha verify` on one exited 0 with zero findings.

## Wave-21 blockers: honestly repaired or intentionally preserved?

The two wave-21 blocking defects are repaired in the precise sense required:

1. **The red wave-21 run is preserved as red evidence, not rewritten.** `results/ci/final_head_tests/w21/` is newly added, not modified history. `make final-head-tests-check` reports wave 21 red, stored and disclosed in D293. The stored run is exactly `47710382492` of `16671503b1ac...`, with the same four generated-artifact failures. The hostile audit states that no green exact-audited-head validation exists (`results/audit/w21_verifier_integration/AUDIT.md:42`).
2. **The stale generated artifacts are current.** `make skip-reconcile-check` and `make w19-ready-verifier-audit-check` both pass in the fresh clone. The current skip reconciliation has 79 receipt rows in 17 groups (the wave-20 and wave-21 archived rows are now included) and zero logical problems; the wave-19 audit's `last_decision_in_this_tree` is D303. These are generated by owning programs and held by byte-comparison gates.

This is the correct repair pattern: preserve failure evidence, advance the frozen base lawfully, regenerate downstream artifacts, then validate the repaired later head. It does not pretend wave 21 became green.

## Wave-21 numbered nonblocking findings: current state

| # | wave-21 finding | wave-22 state independently verified | reading |
|---|---|---|---|
| 1 | Wave-17 closure remains open | Still open. `results/closure_posthoc/w17_execution_resume_admission.json:3,11` records first unheld precondition `wave17_branch_at_fixedpoint_candidate` and verdict `blocked_before_first_candidate_push`. D296 adds endgame consequence evidence but closes nothing. | intentionally preserved; evidence deepened |
| 2 | Release-order CI closure open | Still open. Final status is OPEN, not STALE: pre-CI layers hold; CI fails because active slots contain stale/moved wave-16 bytes. D295 adds the machine-readable dependency/non-substitution model. | intentionally preserved; model improved |
| 3 | Container reproduction debt substantial | Partially addressed. D298 binds exact wave-21-head local container sample evidence: 12/12 regenerated worlds match, network `none` (`results/repro/pool_env/operator_execution_w21/OPERATOR_EXECUTION.json:132`). The same artifact says no full-pool, hosted, third-party, later-commit or other-machine evidence (`:139-142`). Third-party readiness remains readiness-only (`results/repro/thirdparty_readiness_w21/THIRD_PARTY_REPLICATION_READINESS.json:21,54`). | real bounded progress; core debt preserved |
| 4 | Lane aggregation incomplete | Still incomplete. The coverage document says 59 of 146 rows are in receipt/closed-head/existing-gate/suite and 87 are worker-only, though 80 of those are builders/tools and only 7 are checks; 4 checks await closed-wave experiments (`docs/LANE_CHECK_TIER.md:12-18`). | machinery/classification improved; core debt preserved |
| 5 | Original wave-16 exact-head local row absent | Unchanged. Tracking remains open because no consistent tracked bundle holds a local row of the exact wave-16 final head (`results/ci/final_head_export_tracking/W16_EXPORT_TRACKING.md:12`). | intentionally preserved |
| 6 | Owner decisions open | Still open. The external-evidence verdict records no attestation supplied and no owner decision made (`results/owner_decision_execution_dossier/EXTERNAL_EVIDENCE_DEEPENING.json:12513-12516`); the publication package records owner decision/upload false (`results/release/publication_evidence_package.json:812-814`). | intentionally preserved; dependency evidence improved |
| 7 | Checkpoints overlap evidence work, not orthogonal science | Still true and now explicit in D303. The ten lanes are substantive evidence-system/post-hoc work, not ten independent scientific measurements. | honestly bounded |
| 8 | Release artifacts name an ancestor source commit | Still true. The package names source commit `cc53a855bb9bd58675a3c1ce9643f65ff1a71541` and explicitly warns not to redescribe it as exact-final-head upload evidence (`docs/PUBLICATION_EVIDENCE_PACKAGE.md:26-32`). | clarified; remains a boundary |
| 9 | Prior verifier's single-branch provenance limitation | This was a verifier-process limitation, not tree debt. I fetched public hillclimb branches/tags before running provenance. The gate passed; it still documents some unresolved object locators rather than hiding them. | not applicable as a tree defect; verification coverage improved |
| 10 | No broad local green receipt after repair | Materially addressed for the repaired wave-22 head. The machine-local row exists and is internally consistent, and the exact hosted run is now completed green in both tiers. The local row remains non-portable/self-reported by design, but hosted evidence no longer leaves validation absent. | addressed; local-row caveat remains |

## Are the ten accepted checkpoints real improvements?

Yes, within their disclosed evidentiary scope:

1. **skipreconcile/w19 fixedpoint (D292):** real repair; both failing wave-21 gates now pass in a fresh clone.
2. **exact-finalhead hosted completion (D293-D294):** real evidence continuity; wave-21 red bytes are stored, the frozen base advances, and no false green claim appears.
3. **release-CI open-layer model (D295):** real dependency machinery and negative controls; it correctly refuses substitution of exact-head evidence, wave-17 progress or archived receipts for closure.
4. **wave-17 endgame (D296):** real reobservation and consequence pricing; it preserves the exact-ref/fixed-point blocker and closes nothing.
5. **adversarial wave-21 audit (D297):** real machine-checked hostile accounting; it reproduces the old defects at the audited head and distinguishes correction in the later tree from validation of that old head (`results/audit/w21_verifier_integration/AUDIT.md:3`).
6. **container replication deepening (D298):** real exact wave-21-head sample execution evidence, tightly bounded and not overclaimed.
7. **H5 false-positive adjudication infrastructure (D299):** real pre-label contracts. The worksheet is honestly header-only because no independent human labels exist (`results/v22_fp_adjudication_protocol_contract/BLINDED_WORKSHEET.md:5`) and forbids rows before a real reconciliation lock (`:20`).
8. **publication owner-execution proof (D300):** real strengthening of credential scoping, dependency closure, rollback consequences and verification design. It does not execute or decide anything.
9. **closed-wave activation census (D301):** real negative machinery: zero lawful current-byte pairs (`results/lane_check_tier/W17_CLOSEDWAVE_ACTIVATION.json:16-18`), state `blocked_no_lawful_current_byte_pair_visible` (`:717`), no experiment run.
10. **scientific negative-result continuation (D302):** real post-hoc boundary analysis. It states at the top that no registered point, interval, verdict or scientific status moves (`results/v22_scientific_boundary/SUMMARY.md:3`), keeps the H5 companion guard failure in force (`:25`) and does not decide the revenue-field owner question (`:70`).

These are genuine improvements, but they overlap and are mostly evidence infrastructure/post-hoc analysis. They are not independent scientific measurements.

## Secrets, privacy and owner-action hygiene

`make privacy-gate` passed over 7,835 files with zero findings. I independently scanned every added diff line for common GitHub/OpenAI/Hugging Face/AWS token shapes, bearer literals, private-key blocks, `docs/private` references and AI-attribution strings; there were no hits. `git ls-files 'docs/private*'` is empty.

Remote state independently observed:

- zero open GitHub pull requests;
- tags remain only `prereg-v1`, `prereg-v2` and `v2.1-corrected-artifacts`;
- the only GitHub release object is the pre-existing draft for `v2.1-corrected-artifacts`, created/updated on 2026-11-30;
- public Hugging Face dataset `caiotheodoro/malha-benchmark` remains at `f862c83141bb74d348ee811998b80ab2331444e1`, last modified `2026-11-30T05:05:14Z`;
- remote wave 17 remains `f1caac4fde598019c4f8f1ccfe5b17b289c3f495`.

The publication evidence package itself says it decides and publishes nothing (`docs/PUBLICATION_EVIDENCE_PACKAGE.md:6`) and records upload, GitHub release, HF upload, owner decision and credential embedding/reading as false (`:16-20`). I found no owner action, upload or credential leak.

## Generated-number discipline and scientific framing

The scientific boundary is conservative. README did not change in the wave-22 range. The registered result inputs did not move. Paper prose source did not change; the visible paper-input change is generated provenance macro movement from D291 to D303 plus regenerated PDFs. New result documents are generated artifacts and label themselves post hoc.

I found no scientific overclaim. The wave-22 H5/scientific artifact repeatedly separates robustness arithmetic from registered interpretation. The false-positive infrastructure fabricates no labels. The owner/publication packages fabricate no attestations, credentials or external evidence. The hostile audit explicitly refuses to treat itself as validation of either the audited or current head.

The integration report itself is largely accurate, including its then-correct statement that hosted validation was in progress. It is now out of date only because the run subsequently completed green. Its one independently detected factual mismatch is the small aggregate diff-stat error noted above.

## Nonblocking findings

1. Release ordering remains **OPEN** because the CI receipt layer does not hold; exact-head green does not transfer slots or close a wave.
2. Wave 17 remains open and blocked before the first manually reviewed candidate push.
3. Container reproduction debt remains substantial: no full-pool execution, no hosted container execution, no third-party reproduction, no other-machine evidence, and no evidence claim beyond exact wave-21-head local sample scope.
4. Lane aggregation remains incomplete: 87 of 146 target rows are worker-only, though most are builders/tools and only 7 are checks; 4 checks still await lawful closed-wave experiments of current bytes.
5. The original wave-16 exact-head local row remains absent and openly tracked.
6. Owner decisions, attestations, external evidence slots and human false-positive adjudication remain open; no label or decision exists.
7. Release/HF artifacts intentionally name ancestor source commit `cc53a855bb9b`; they are not exact-final-head publication evidence.
8. The exact local validation row is self-reported machine-local evidence by design. It is internally consistent, and hosted green now supplies the strong evidence, but the local row itself is not portable proof that the local run occurred.
9. The ten accepted checkpoints are overlapping evidence-engineering/post-hoc work, not ten independent scientific measurements.
10. The integration report's aggregate diff statistics are off by five insertions and five deletions at the final head. This does not affect the tree, but should be corrected in future reporting discipline.
11. My provenance gate passed, but it continued to disclose some unresolved public object locators in this clone rather than proving every object locally; I corroborated the important branch/tag/release/HF state with direct remote reads.

## Bottom line

**Ready.** The wave-22 integration is frozen-compliant, privacy-clean, scientifically conservative and reproducible under its generated-artifact gates. It honestly repairs the wave-21 integration defect without erasing red evidence. The exact final head now has completed hosted green validation in both tiers, independently harvested from GitHub artifacts. Remaining wave-17, release-CI, owner, reproduction and lane-aggregation debts are openly preserved rather than hidden. They are scope limitations, not integration blockers at this head.
