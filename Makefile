.PHONY: spec sync sync-all validate test lint generate verify privacy-gate \
        bootstrap doctor tesseract5 rebuild-v22 repro-v22 repro-pool repro-pool-full repro fresh-clone-check \
        repro-pool-probe repro-pool-receipt repro-pool-full-receipt repro-pool-env-check repro-pool-controls repro-pool-status \
        repro-pool-container-plan repro-pool-container-full-plan repro-pool-container-preflight repro-pool-container-build \
        repro-pool-container-receipt repro-pool-container-full-receipt repro-pool-container-check repro-pool-container-controls \
        repro-pool-evidence-check repro-pool-container-readiness repro-pool-container-readiness-check \
        repro-pool-execution-packet repro-pool-execution-packet-check \
        repro-pool-operator-execution-plan repro-pool-operator-local-sample repro-pool-operator-execution-check \
        repro-pool-w20-currenthead-evidence-build repro-pool-w20-currenthead-evidence-check \
        repro-pool-w21-currenthead-evidence-build repro-pool-w21-currenthead-evidence-check \
        repro-pool-w22-currenthead-evidence-build repro-pool-w22-currenthead-evidence-check repro-pool-w22-currenthead-local-full \
        hosted-container-push-execution-check hosted-container-exactw24-full-execution-check \
        hosted-container-exactw25-full-execution-check \
        hosted-container-exactw26-full-execution-check \
        hosted-container-exactw27-full-execution-check \
        hosted-validation-w25-trigger-red-evidence-check \
        hosted-container-dispatch-intake-observe hosted-container-dispatch-intake hosted-container-dispatch-intake-check \
        thirdparty-w21-readiness thirdparty-w21-readiness-check \
        thirdparty-execution-proof thirdparty-execution-proof-check \
        external-replication-endgame external-replication-endgame-check \
        provenance-gate frozen-gate append-only-gate decision-metadata decision-metadata-check \
        decision-metadata-gate decision-merge-order export-check release release-check release-index \
        realism-audit realism-check arxiv-package arxiv-check \
        hf-artifacts hf-check hf-plan overlay-pool overlay-check overlay-status overlay-replicate-check overlay-replicate-status hf-cross-gzip hf-cross-gzip-check \
        hf-fresh release-refresh hf-publish hf-offline-proof hf-offline-proof-check hf-remote-compare \
        hf-readiness hf-readiness-attacks hf-commands hf-upload-gate \
        hf-viewer-loadability hf-viewer-loadability-check hf-viewer-loadability-gate \
        publication-evidence-package publication-evidence-package-check \
        release-order release-order-check release-close release-closure-check \
        closure-fixedpoint-plan closure-fixedpoint-run closure-fixedpoint-check closure-fixedpoint-stanza closure-stopped-calls-posthoc-check \
        closure-step-semantics closure-step-semantics-check \
        closure-endgame-plan closure-endgame-build closure-endgame-check \
        ci-receipt-closure-plan ci-receipt-closure-build ci-receipt-closure-check ci-receipt-closure-fetch-dry-run \
        ci-receipt ci-receipt-check ci-observe \
        ci-receipt-check-all ci-fetch ci-archive-check ci-archive-status slot-transition-check slot-transition-gate \
        ci-final-head ci-final-head-check ci-final-head-dry-run \
        final-head-tests-run final-head-tests-observe final-head-tests-gate final-head-tests \
        final-head-tests-dry-run final-head-tests-check \
        final-head-export final-head-export-verify final-head-export-store final-head-local-check \
        final-head-export-rehearsal final-head-export-rehearsal-check \
        final-head-export-tracking final-head-export-tracking-check \
        release-records release-records-check release-records-status release-records-observe \
        w11-adversarial-audit w11-adversarial-audit-check \
        w12-adversarial-audit w12-adversarial-audit-check \
        lane-check-tier lane-check-tier-closed lane-check-tier-plan lane-check-tier-probe lane-check-tier-experiment \
        lane-check-tier-controls lane-check-tier-build lane-check-tier-check \
        lane-closedwave-debt-check lane-closedwave-readiness lane-closedwave-readiness-check lane-closedwave-readiness-scan \
        lane-closedwave-experiment lane-closedwave-experiment-plan \
        h5-first-read-wording h5-first-read-wording-check \
        h5-wording-qualification h5-wording-qualification-check \
        w13-adversarial-audit w13-adversarial-audit-check w13-unaggregated-checks \
        w14-adversarial-audit w14-adversarial-audit-check \
        w15-adversarial-audit w15-adversarial-audit-check \
        w16-adversarial-audit w16-adversarial-audit-check \
        w17-adversarial-audit w17-adversarial-audit-check \
        w18-adversarial-audit w18-adversarial-audit-check \
        w19-ready-verifier-audit w19-ready-verifier-audit-check \
        skip-reconcile skip-reconcile-check skip-explain \
        skip-profile-replay skip-profile-check skip-profile-reach skip-profile-render \
        slot-tier slot-guard-check slot-guard-reach \
        evidence-atomicity-gate evidence-atomicity-check evidence-atomicity-write evidence-atomicity-graph \
        final-head-tier final-head-tier-plan \
        run-attempts run-attempts-dry-run run-attempts-check \
        fresh-receipt fresh-receipt-check \
        fp-readiness fp-status \
        fp-live-receipt fp-blinding fp-blind-view fp-blind-view-audit fp-blind-packet \
        fp-protocol fp-protocol-check fp-dry-run fp-role-packet fp-close \
        fp-machine-dry-run fp-machine-dry-run-check fp-machine-dry-run-verify fp-packet-receipt \
        fp-packet-completion fp-packet-completion-check fp-packet-completion-verify fp-packet-completion-live fp-execution fp-execution-check fp-execution-preflight \
        fp-adjudication-rehearsal fp-adjudication-rehearsal-check fp-adjudication-rehearsal-verify fp-adjudication-rehearsal-commands \
        fp-adjudication-absence fp-adjudication-absence-check fp-adjudication-absence-verify fp-adjudication-absence-commands \
        fp-adjudication-guard fp-adjudication-guard-check fp-adjudication-guard-verify fp-adjudication-guard-commands fp-close-audit \
        fp-adjudication-human-package fp-adjudication-human-package-check fp-adjudication-human-package-verify fp-adjudication-human-package-audit \
        fp-adjudication-execution-automation fp-adjudication-execution-automation-check fp-adjudication-execution-automation-verify fp-adjudication-execution-refresh-audit \
        fp-adjudication-execution-owner-preconditions fp-adjudication-execution-operator-next fp-adjudication-execution-validate-csv fp-adjudication-execution-drills \
        fp-adjudication-owner-cascade fp-adjudication-owner-cascade-check fp-adjudication-owner-cascade-verify fp-adjudication-owner-cascade-refresh \
        fp-adjudication-owner-cascade-agenda fp-adjudication-owner-cascade-drills \
        fp-adjudication-execution-packet fp-adjudication-execution-packet-check fp-adjudication-execution-packet-verify \
        fp-adjudication-packet fp-adjudication-packet-verify \
        fp-adjudication-blind-workflow fp-adjudication-blind-workflow-check fp-adjudication-blind-workflow-verify \
        fp-adjudication-blind-workflow-validate-rater-archive fp-adjudication-blind-workflow-validate-adjudication-csv \
        fp-adjudication-blind-workflow-cascade-preview fp-adjudication-blind-workflow-owner-packet \
        fp-adjudication-humanpacket-ops fp-adjudication-humanpacket-ops-check fp-adjudication-humanpacket-ops-verify \
        fp-adjudication-humanpacket-custody-event fp-adjudication-humanpacket-scan-packet fp-adjudication-humanpacket-export \
        owner-fp-hf-endgame owner-fp-hf-endgame-check \
        owner-fp-execution-barrier owner-fp-execution-barrier-check \
        seed521-design seed521-design-check \
        coverage-design coverage-design-check \
        seed521-overlay seed521-overlay-check seed521-overlay-world \
        seed521-adoption seed521-adoption-check seed521-adoption-status \
        seed521-migration seed521-migration-check seed521-pinned-tests \
        seed521-postanchor seed521-postanchor-check \
        seed521-anchor-cause seed521-anchor-cause-check \
        seed521-lineage seed521-lineage-check seed521-lineage-patch \
        seed521-owner-package seed521-owner-check seed521-owner-rehearse seed521-owner-status \
        seed521-rehearsal seed521-rehearsal-check seed521-owner-preflight seed521-owner-execute \
        seed521-remediation seed521-remediation-check seed521-remediation-build-check \
        seed521-blast-radius seed521-blast-radius-check seed521-blast-radius-build-check \
        seed521-owner-readiness seed521-owner-readiness-check seed521-owner-readiness-build-check \
        seed521-execution-readiness seed521-execution-readiness-check \
        revenue-field revenue-field-check revenue-field-owner revenue-field-owner-check \
        revenue-field-decision revenue-field-decision-check \
        revenue-field-lineage revenue-field-lineage-check revenue-field-lineage-census-check \
        revenue-field-rehearsal revenue-field-rehearsal-check \
        revenue-field-deepening revenue-field-deepening-check revenue-field-deepening-census-check revenue-field-no-adoption revenue-field-adoption-gate \
        revenue-field-execution revenue-field-execution-check \
        revenue-field-cascade revenue-field-cascade-check \
        paper-pdf paper-preflight paper-preflight-check \
        writers-audit writers-check \
        h5-depth h5-depth-check h5-depth-chain-check \
        h5-counterfactual h5-counterfactual-check \
        h5-guard-sensitivity h5-guard-sensitivity-check \
        h5-interaction h5-interaction-check \
        h5-statistical h5-statistical-check \
        training-claim training-claim-check \
        claim-readability claim-readability-check \
        missing-cells-controller missing-cells-controller-check \
        prereg-v3-owner-package prereg-v3-owner-check prereg-v3-preflight prereg-v3-postflight \
        prereg-v3-execution-pack prereg-v3-execution-check prereg-v3-verify-object prereg-v3-stage \
        prereg-v3-certificate prereg-v3-certificate-check prereg-v3-certificate-gate prereg-v3-observe \
        prereg-v3-packet prereg-v3-packet-check prereg-v3-packet-gate \
        owner-decision-dossier owner-decision-dossier-check \
        d369-follower-fixedpoint d369-follower-fixedpoint-plan d369-follower-fixedpoint-check

# A Tesseract 5 installed by scripts/install_tesseract5.sh is used unless the
# caller already chose a binary. Without either, the binary on PATH is used.
ifeq ($(origin MALHA_TESSERACT_CMD),undefined)
ifneq ($(wildcard .tools/tesseract5/bin/tesseract),)
export MALHA_TESSERACT_CMD := $(CURDIR)/.tools/tesseract5/bin/tesseract
endif
endif

bootstrap:   ## fresh clone: locked env + report of what this machine can reproduce
	bash scripts/bootstrap.sh

doctor:      ## report only: python, lock, tesseract, tectonic, runnable tiers
	bash scripts/bootstrap.sh --doctor

tesseract5:  ## pinned user-space Tesseract 5.5.5 + por into .tools/ (linux-64, no sudo)
	bash scripts/install_tesseract5.sh

rebuild-v22: ## regenerate v2.2 analysis, tables, figures, prose macros (no API, no pool)
	bash scripts/rebuild_v22.sh

repro-v22:   ## rebuild-v22, then fail unless the tracked tree is byte-identical
	bash scripts/repro_check.sh

writers-audit:  ## D106: run each rebuild-v22 step alone in a scratch copy; which step writes which file, and is any file left short of the committed one; write results/v22/WRITERS.json
	uv run python scripts/audit_v22_writers.py

writers-check:  ## D106: same run, write nothing, fail unless the report equals the committed one and its verdict is ok
	uv run python scripts/audit_v22_writers.py --check

repro-pool:  ## regenerate 2 seeds per slice x 3 noises, compare with committed world hashes
	uv run python scripts/verify_pool_repro.py --sample

repro-pool-full:  ## regenerate all 270 v2.2 worlds and compare (minutes on 8 cores)
	uv run python scripts/verify_pool_repro.py --workers $${WORKERS:-8} --out $${OUT:-results/generated/pool_repro_report.json}

repro-pool-probe:  ## D193: which Tesseract the pool check would use here and whether it is refused (exit 3) -- regenerates nothing
	uv run python scripts/repro_pool_env.py probe

repro-pool-receipt:  ## D193: probe, then the pool sample only if not refused; write a receipt that says refused, reproduced or mismatch, and hosted or local (OUT=<file>; default is gitignored)
	uv run python scripts/repro_pool_env.py run --sample --workers $${WORKERS:-2} $(if $(OUT),--out $(OUT),)

repro-pool-full-receipt:  ## D216: probe, then every selected pool world only if not refused; write a receipt with its scope (minutes; OUT=<file>; default is gitignored)
	uv run python scripts/repro_pool_env.py run --workers $${WORKERS:-8} $(if $(OUT),--out $(OUT),)

repro-pool-env-check:  ## D193: the tracked local receipt reads as what it recorded (a refusal is not a reproduction, a local run is not a hosted one); runs no Tesseract
	uv run python scripts/repro_pool_env.py check

repro-pool-controls:  ## D193: offline negative controls -- fake binaries, each must get its verdict; the pool check must exit 3 and write nothing
	uv run python scripts/repro_pool_env.py controls

repro-pool-status:  ## D193: the tracked records about the pool check, each labelled hosted or local, sample or full, with its commit
	uv run python scripts/repro_pool_env.py status

repro-pool-container-plan:  ## D201/D216: print the docker build and sample run commands of the container route for HEAD -- calls no docker, writes nothing
	uv run python scripts/repro_pool_container.py plan

repro-pool-container-full-plan:  ## D216: print the full-pool container run for HEAD as a dry-run -- calls no docker, writes nothing, regenerates nothing
	uv run python scripts/repro_pool_container.py plan --full

repro-pool-container-preflight:  ## D201: is this host able to run the container route (a clone, a clean commit, docker, a daemon, an image of HEAD); exit 3 if refused -- builds nothing
	uv run python scripts/repro_pool_container.py preflight

repro-pool-container-build:  ## D201: git archive HEAD | docker build -f tools/repro-pool.Dockerfile, the image labelled with the commit (needs docker and the network once; pushes nothing)
	uv run python scripts/repro_pool_container.py build

repro-pool-container-receipt:  ## D201/D216: refuse unless the exact inspected image of HEAD is present; run the pool sample inside it with --network none; write a receipt bounded as sample evidence (OUT=<file>; default is gitignored; CPUS, WORKERS default 2)
	uv run python scripts/repro_pool_container.py run --cpus $${CPUS:-2} --workers $${WORKERS:-2} $(if $(OUT),--out $(OUT),)

repro-pool-container-full-receipt:  ## D216: the exact-image container route for every selected pool world (minutes; OUT=<file>; default is gitignored; CPUS, WORKERS default 8)
	uv run python scripts/repro_pool_container.py run --full --cpus $${CPUS:-8} --workers $${WORKERS:-8} $(if $(OUT),--out $(OUT),)

repro-pool-container-check:  ## D201/D216: every tracked container receipt reads as what it recorded; sample is never read as full-pool evidence; runs no docker and no Tesseract
	uv run python scripts/repro_pool_container.py check

repro-pool-container-controls:  ## D201/D216: offline negative controls -- fake docker programs, exact-image and scope tamperings; a refused host must start no container
	uv run python scripts/repro_pool_container.py controls

repro-pool-evidence-check:  ## D237/D252: every tracked container-evidence matrix is the deterministic rendering of the tracked receipts at its reference commit; sample is never promoted to full-pool evidence
	uv run python scripts/repro_pool_evidence.py check

repro-pool-container-readiness:  ## D252: write the wave-17-head container evidence/readiness JSON and Markdown; runs no docker, no Tesseract and no world regeneration
	uv run python scripts/repro_pool_container_readiness.py write

repro-pool-container-readiness-check:  ## D252: the wave-17-head readiness artifacts are the deterministic rendering; procedure is never read as execution evidence
	uv run python scripts/repro_pool_container_readiness.py check

repro-pool-execution-packet:  ## D264: write the exact wave-18-head sample/full manual-hosted container execution packets; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_execution_packet.py write

repro-pool-execution-packet-check:  ## D264: the exact-head execution packets are the deterministic rendering and stay typed prepared_not_executed; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_execution_packet.py check

repro-pool-operator-execution-plan:  ## D273: print the one-command local sample and manual-hosted operator paths -- contacts nothing, builds nothing, regenerates nothing
	uv run python scripts/repro_pool_operator_execution.py plan

repro-pool-operator-local-sample:  ## D273: execute only the exact wave-18-head local container sample and install its bound receipt (explicit operator path; never full pool)
	uv run python scripts/repro_pool_operator_execution.py local-sample --execute

repro-pool-operator-execution-check:  ## D273: the committed wave-18 local sample execution report, local binding and receipt agree and never claim full-pool/hosted/third-party evidence; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_operator_execution.py check

repro-pool-w20-currenthead-evidence-build:  ## D286: write the exact wave-20-head execution packet and evidence matrix only; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_w20_currenthead_evidence.py write-static-inputs

repro-pool-w20-currenthead-evidence-check:  ## D286/D321: exact wave-20-head local sample evidence is bound, exact full-pool/third-party absences hold, and the wave-24 hosted row stays non-exact sample evidence; offline
	uv run python scripts/repro_pool_w20_currenthead_evidence.py check

repro-pool-w21-currenthead-evidence-build:  ## D298: write the exact wave-21-head execution packet and evidence matrix only; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_w21_currenthead_evidence.py write-static-inputs

repro-pool-w21-currenthead-evidence-check:  ## D298/D321: exact wave-21-head local sample evidence is bound, exact full-pool/third-party absences hold, and the wave-24 hosted row stays non-exact sample evidence; offline
	uv run python scripts/repro_pool_w21_currenthead_evidence.py check

hosted-container-dispatch-intake-observe:  ## D311: read-only pinned observation of GitHub workflow registration and remote heads; never dispatches, writes a remote ref or starts a container
	uv run python scripts/hosted_container_dispatch_intake.py observe

hosted-container-dispatch-intake:  ## D311: write the deterministic hosted/manual container dispatch intake report from the pinned observation; no network, docker or world regeneration
	uv run python scripts/hosted_container_dispatch_intake.py write

hosted-container-dispatch-intake-check:  ## D311: intake artifacts are the deterministic readiness-only rendering; the intake itself claims no hosted execution or pool reproduction
	uv run python scripts/hosted_container_dispatch_intake.py check

thirdparty-w21-readiness:  ## D298: write the exact wave-21-head third-party replication readiness packet only; clones nothing, runs no validation, docker, container or world
	uv run python scripts/thirdparty_w21_readiness.py write

thirdparty-w21-readiness-check:  ## D298: exact wave-21-head third-party readiness is the deterministic readiness-only packet; no execution, attestation or third-party evidence is claimed
	uv run python scripts/thirdparty_w21_readiness.py check

repro-pool-w22-currenthead-evidence-build:  ## D310: write the exact wave-22-head execution packet, prior-sample harvest and evidence matrix only; runs no docker, no API and no world regeneration
	uv run python scripts/repro_pool_w22_currenthead_evidence.py write-static-inputs

repro-pool-w22-currenthead-evidence-check:  ## D310/D321: exact wave-22-head bounded local full-pool evidence is bound; prior sample is never promoted, third-party evidence stays absent, and the wave-24 hosted row stays non-exact sample evidence; offline
	uv run python scripts/repro_pool_w22_currenthead_evidence.py check

repro-pool-w22-currenthead-local-full:  ## D310: execute the exact wave-22-head bounded local full-pool container measurement (heavy; explicit; CPUS/WORKERS capped at 2 in the lane wrapper)
	uv run python scripts/repro_pool_w22_currenthead_evidence.py local-full --execute --cpus $${CPUS:-2} --workers $${WORKERS:-2}

hosted-container-push-execution-check:  ## D321: the preserved GitHub-hosted exact-commit sample container receipt is bound to completed successful Actions observations; never full-pool or third-party evidence; offline
	uv run python scripts/hosted_container_push_execution.py check

hosted-container-exactw24-full-execution-check:  ## D336: the preserved GitHub-hosted exact wave-24 full-pool container receipt is bound to completed successful Actions observations; never third-party, independent-operator, arbitrary-machine or later-commit evidence; offline
	uv run python scripts/hosted_container_exactw24_full_execution.py check

hosted-container-exactw25-full-execution-check:  ## D342: the preserved GitHub-hosted exact wave-25 full-pool container receipt is bound to completed successful Actions observations; never third-party, independent-operator, arbitrary-machine or later-commit evidence; offline
	uv run python scripts/hosted_container_exactw25_full_execution.py check

hosted-container-exactw26-full-execution-check:  ## D356: the preserved GitHub-hosted exact wave-26 full-pool container receipt is bound to completed successful Actions observations; never third-party, independent-operator, arbitrary-machine or later-commit evidence; offline
	uv run python scripts/hosted_container_exactw26_full_execution.py check

hosted-container-exactw27-full-execution-check:  ## D368: the preserved GitHub-hosted exact wave-27 full-pool container receipt is bound to completed successful Actions observations; never third-party, independent-operator, arbitrary-machine or later-commit evidence; offline
	uv run python scripts/hosted_container_exactw27_full_execution.py check

hosted-validation-w25-trigger-red-evidence-check:  ## D336: the byte-stored ordinary repro run of the wave-25 trigger commit is red validation evidence only; never green, container, wave-24 or later-commit evidence; offline
	uv run python scripts/hosted_validation_w25_trigger_red_evidence.py check

hosted-validation-w25-exactfinalhead-green-evidence-check:  ## D341: the byte-stored ordinary repro run of the wave-25 exact final head is green validation evidence only; never container, publication, release-closure, other-commit or owner evidence; offline
	uv run python scripts/hosted_validation_w25_exactfinalhead_green_evidence.py check

thirdparty-execution-proof:  ## D312: write the third-party packet execution-proof contract only; clones nothing, runs no validation, docker, container, world or rehearsal
	uv run python scripts/thirdparty_execution_proof.py write

thirdparty-execution-proof-check:  ## D312: the execution-proof contract is deterministic and keeps synthetic rehearsal, attestation and third-party evidence boundaries distinct; runs no rehearsal or container
	uv run python scripts/thirdparty_execution_proof.py check

external-replication-endgame:  ## D343: write the exact wave-25 external replication packet format, custody/consequence controls and exact negative state only; executes nothing
	uv run python scripts/external_replication_endgame.py write

external-replication-endgame-check:  ## D343: external replication packet artifacts are deterministic, mutation controls reject evidence overclaims, and no third-party/independent/arbitrary-machine evidence is claimed; offline
	uv run python scripts/external_replication_endgame.py check

realism-audit:  ## D068: rebuild the generator texture audit and the v3 overlay diagnostics (minutes; no API)
	uv run python scripts/audit_generator_realism.py

realism-check:  ## D068: fail unless results/v22/realism is what the audit script writes now
	uv run python scripts/audit_generator_realism.py --check

overlay-pool:  ## D078: build the paired control/overlay pool for seeds 801-860 (minutes; no API)
	uv run python scripts/v3_overlay_harness.py generate --workers $${WORKERS:-4}

overlay-check:  ## D078: design, protocol, plan and analysis are current; a sample of the pool rebuilds to the committed hashes
	uv run python scripts/v3_overlay_harness.py design --check
	uv run python scripts/v3_overlay_harness.py protocol --check
	uv run python scripts/v3_overlay_harness.py plan --check
	uv run python scripts/v3_overlay_harness.py analyze --check
	uv run python scripts/v3_overlay_harness.py generate --check --sample 4

overlay-status:  ## D078: rows, pairs and spend recorded so far
	uv run python scripts/v3_overlay_harness.py status

overlay-replicate-check:  ## D088: second-episode protocol, plan and analysis are current; the replicate shards begin with the D078 bytes
	uv run python scripts/v3_overlay_replicate.py protocol --check
	uv run python scripts/v3_overlay_replicate.py plan --check
	uv run python scripts/v3_overlay_replicate.py seed
	uv run python scripts/v3_overlay_replicate.py analyze --check

overlay-replicate-status:  ## D088: episode-1 rows and added spend recorded so far
	uv run python scripts/v3_overlay_replicate.py status

seed521-design:  ## D084: rebuild the gen 3.0 design measurements (aggregate-row rule, per-injector streams; minutes; no API)
	uv run python scripts/v3_seed521_design.py build --workers $${WORKERS:-4}

seed521-design-check:  ## D084: fail unless results/v3_design/seed521_design.json is what the script writes now
	uv run python scripts/v3_seed521_design.py build --check --workers $${WORKERS:-4}

coverage-design:  ## D094: rebuild the gen 3.0 target-coverage sweep, ledger and no-op guard measurements (minutes; no API)
	uv run python scripts/v3_coverage_design.py build --workers $${WORKERS:-4}

h5-depth:  ## D126 (wave-7 lane h5-dateformat-semantic-decomposition): POST HOC, the H5 cell by defect and the date-format reading stress-tested; committed rows only, no world, no API; writes results/v22/posthoc_h5_depth/ and three paper tables
	uv run python scripts/posthoc_h5_depth.py

missing-cells-controller:  ## resume manifest, journal/row audit and stub negative controls of the missing-cells guard (D138; no model call)
	uv run python scripts/v22_missing_cells_controller.py all

missing-cells-controller-check:  ## same build, write nothing, fail unless the committed files are current and hold
	uv run python scripts/v22_missing_cells_controller.py all --check

h5-depth-check:  ## same build, write nothing, fail unless the committed outputs are the ones it writes
	uv run python scripts/posthoc_h5_depth.py --check

h5-counterfactual:  ## D150 (wave-9 lane h5-counterfactual-decomposition): POST HOC, the registered H5 margin split into a parser term and a residual: normalisation only, class excluded, semantic only, on shared resamples; committed rows only, no world, no API; writes results/v22/posthoc_h5_counterfactual/
	uv run python scripts/posthoc_h5_counterfactual.py

h5-counterfactual-check:  ## same build, write nothing, fail unless the committed outputs are the ones it writes
	uv run python scripts/posthoc_h5_counterfactual.py --check

h5-guard-sensitivity:  ## lane h5-guard-sensitivity-hardening: POST HOC, the guards of the D150 build under mutation: what is refused, what requires rewording, what is accepted; margins per guard; artifact edits and row edits in memory, one run of the D150 analysis per row mutation (minutes, one core); no world, no API; writes results/v22_h5_guard_sensitivity/
	uv run python scripts/posthoc_h5_guard_sensitivity.py

h5-guard-sensitivity-check:  ## same build, write nothing, fail unless the committed outputs are the ones it writes
	uv run python scripts/posthoc_h5_guard_sensitivity.py --check

h5-interaction:  ## lane h5-semantic-decomposition-deepening: POST HOC, the H5 margin as a date-format component, a semantic component under an assumed reference level and an interaction, each with a control; a repair sweep, a world-level split, the wording change against the classes not reworded, a framing table and the build's guards under mutation; committed rows only, no world, no API (under a minute, one core); writes results/v22_h5_interaction/
	uv run python scripts/posthoc_h5_interaction.py

h5-interaction-check:  ## same build, write nothing, fail unless the committed outputs are the ones it writes
	uv run python scripts/posthoc_h5_interaction.py --check

h5-statistical:  ## lane h5-semantic-statistical-deepening-retry: POST HOC, the H5 decomposition under interval-method, interval-level, bootstrap-seed and leave-one-world-out sensitivity; cost-weighted recall against false-positive rework; a named post hoc multiplicity family; and generated wording controls under mutation; committed rows only, no world, no API (under a minute, one core); writes results/v22_h5_statistical/
	uv run python scripts/posthoc_h5_statistical.py

h5-statistical-check:  ## same build, write nothing, fail unless the committed outputs are the ones it writes
	uv run python scripts/posthoc_h5_statistical.py --check

training-claim:  ## D160 (wave-10 lane training-count-claim-gate): POST HOC, the training paragraph's episode count built from the committed rows of results/v2/episodes_8b.jsonl; no episode run or rescored; writes results/v2_training_claim/training_claim.json
	uv run python scripts/training_claim_gate.py

claim-readability:  ## D185 (wave-12 lane paper-claim-readability-audit): POST HOC, README, blog, llms.txt and the paper source read against results/v2/analysis.json and against themselves (strong-floor reading, blog amounts, the withdrawn pixel reading, "decisive", caption status, old drafts, typed v2.1 figures, figure files); no episode, no TeX run; writes results/audit/claim_readability/claim_readability.json and docs/CLAIM_READABILITY_AUDIT.md
	uv run python scripts/claim_readability_audit.py

claim-readability-check:  ## same reading, write nothing; exit 2 a rule fails, 1 the two committed files are not what the script writes
	uv run python scripts/claim_readability_audit.py --check

training-claim-check:  ## same build, write nothing; fail unless the artifact is current, README, abstract and the other registered spans carry its sentence and no other number, nothing else restates the count, and paper/malha.pdf is the PDF of the source that was read
	uv run python scripts/training_claim_gate.py --check

h5-depth-chain-check:  ## D131 (wave-8 lane h5-depth-rebuild-integration), since D150 for the D150 step too (STEP=depth|counterfactual picks one): the D126 script is one step of scripts/rebuild_v22.sh, after every step whose output it reads; its inputs are the files the artifact was built from; WRITERS.json names it the one writer of its five outputs; writes nothing; REBUILD=1 also rebuilds the outputs in memory and compares
	uv run python scripts/check_h5_depth_chain.py $(if $(REBUILD),--rebuild) $(if $(STEP),--step $(STEP))

oracle-converse:  ## D119: the oracle gate asked in the other direction; needs the pool worlds: make oracle-converse POOL=<dir>
	@uv run python scripts/posthoc_oracle_converse.py run --pool $(POOL)

oracle-converse-check:  ## D119: summary == render(report), frozen sources and manifests unchanged; with POOL=<dir> the report is recomputed
	@uv run python scripts/posthoc_oracle_converse.py --check $(if $(POOL),--pool $(POOL),)

revenue-field:  ## D124: the two revenue fields of a world and which one priced what; rebuilds results/v22_revenue_field/ (both registered designs in memory; under a minute; no pool, no API)
	@uv run python scripts/posthoc_revenue_field.py run

revenue-field-check:  ## D124: summary == render(report), hashed inputs unchanged, and the report is what the script writes now
	@uv run python scripts/posthoc_revenue_field.py --check

revenue-base:  ## lane adversarial-paper-provenance-review: rebuild the 90 registered v2.2 worlds in memory and price every committed row on both revenue figures (about a minute; no API)
	@uv run python scripts/posthoc_revenue_base.py

revenue-base-check:  ## same build; write nothing; fail unless results/v22/posthoc_revenue_base and its macros are what the script writes now
	@uv run python scripts/posthoc_revenue_base.py --check

revenue-field-owner:  ## D136: rebuild the owner's package for the revenue-field choice (migration/revenue_field_draft/DECISION_PACKAGE.json, docs/REVENUE_FIELD_OWNER_DECISION.md); patches go to scratch copies only; under a minute; no pool, no API
	@uv run python scripts/revenue_field_owner_decision.py build

revenue-field-owner-check:  ## D136: the package is what the script writes now, the document is its rendering, no draft patch is applied without an owner decision on file
	@uv run python scripts/revenue_field_owner_decision.py check

revenue-field-decision:  ## lane revenue-field-decision-analysis: rebuild results/revenue_field_decision/decision_analysis.json, docs/REVENUE_FIELD_DECISION_ANALYSIS.md and the two path drafts under migration/revenue_field_paths/ (legacy pool from the tags' source in scratch, every committed row on both fields, both paths on scratch copies; about two minutes; no pool, no API)
	@uv run python scripts/revenue_field_decision_analysis.py build

revenue-field-decision-check:  ## same build; write nothing; fail unless the committed report, document and path drafts are what the script writes now and no path is applied or decided
	@uv run python scripts/revenue_field_decision_analysis.py check

revenue-field-lineage:  ## lane revenue-field-owner-decision-deepening: rebuild results/revenue_field_lineage/lineage.json, docs/REVENUE_FIELD_LINEAGE.md and the staged draft under migration/revenue_field_staged/ (both filings of every registered and legacy world rendered in memory, every committed priced row read, the D136 draft applied and reversed on scratch copies; a few minutes; no pool, no API, no network)
	@uv run python scripts/revenue_field_lineage.py build

revenue-field-lineage-check:  ## tier 2 of the lineage check: same build; write nothing; fail unless the committed report, document and drafts are what the script writes now and nothing is applied, decided or hidden under the closing slot
	@uv run python scripts/revenue_field_lineage.py check

revenue-field-lineage-census-check:  ## tier 1 of the lineage check (seconds; no world built, nothing written): the rendering, input pins and row census taken again on this tree; results/ci/ is scanned but not counted, and a priced row there fails. The suite runs the same function
	@uv run python scripts/revenue_field_lineage.py check --no-recompute

revenue-field-rehearsal:  ## lane revenue-field-migration-rehearsal (D173): rebuild results/revenue_field_rehearsal/rehearsal.json and docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md (each option of the D136 draft committed, gated, listed and taken back in a scratch repository; every registered clean world emitted and priced on each tree, two processes; four test files on each tree; several minutes; no pool, no API, no network, nothing pushed)
	@uv run python scripts/revenue_field_migration_rehearsal.py build

revenue-field-rehearsal-check:  ## strong worker-only tier: same full build; write nothing; fail unless the committed report and document are what the script writes now and nothing is applied or decided (the cheap input/census tier is check --no-recompute, run in the suite)
	@uv run python scripts/revenue_field_migration_rehearsal.py check

revenue-field-deepening:  ## lane revenue-field-migration-decision-deepening (D197): rebuild results/revenue_field_deepening/deepening.json, migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json and docs/REVENUE_FIELD_DECISION_DEEPENING.md (readers, prose and training consequences; attacks on worlds built in memory; rollback and the executed decision on scratch copies; a few minutes, one process; no pool, no API, no network)
	@uv run python scripts/revenue_field_decision_deepening.py build

revenue-field-deepening-check:  ## same build; write nothing; fail unless the committed report, package and document are what the script writes now and the decision in force on this tree is no adoption
	@uv run python scripts/revenue_field_decision_deepening.py check

revenue-field-deepening-census-check:  ## tier 1 of that check (seconds; no world built, nothing written): the rendering, the input hashes, the decision in force, and the census of readers, prose and printed amounts taken again on this tree; prose under results/ci/ is read and not counted, and fails the check if it names the revenue or prints an amount. The suite runs the same function
	@uv run python scripts/revenue_field_decision_deepening.py check --no-recompute

revenue-field-no-adoption:  ## D197: execute the decision in force on this tree (reads only); exit 0 while nothing of the D136 draft is adopted, 1 if a draft file is found applied or changed, 2 if an owner decision names an adoption (which this package does not execute)
	@uv run python scripts/revenue_field_decision_deepening.py execute

revenue-field-adoption-gate:  ## D197: exits 2 by design until an adoption is decided by the owner in a later entry; not part of validate
	@uv run python scripts/revenue_field_decision_deepening.py adoption-gate

revenue-field-execution:  ## lane revenue-field-owner-decision-package-deepening (D220): rebuild results/revenue_field_execution/execution.json and docs/REVENUE_FIELD_EXECUTION_DEEPENING.md (the exact freshness closure of the files the D136 draft edits, the rollback rehearsal of each option's patches on scratch copies, the sensitivity of the unresolved H5 wording, and the implementation transcripts; seconds, one process; no pool, no API, no network, nothing rebuilt, nothing decided)
	@uv run python scripts/revenue_field_execution_deepening.py build

revenue-field-execution-check:  ## same build; write nothing; fail unless the committed report and document are what the script writes now, no draft file is applied and the decision in force on this tree is no adoption
	@uv run python scripts/revenue_field_execution_deepening.py check

revenue-field-cascade:  ## D229/D246: rebuild results/revenue_field_cascade/cascade.json (which lineage/rehearsal/deepening/execution and seed-521 consequence/execution-readiness artifacts are stale after the current tree's merges, the conservative rebuild order, and scratch ordering rehearsals; seconds; no artifact builder, no pool, no API, no network)
	@uv run python scripts/revenue_field_execution_deepening.py cascade-build

revenue-field-cascade-check:  ## D229/D246: same detector, write nothing; fail when a cascade artifact needs rebuild, the committed report is not current, or an ordering/self-reference control fails
	@uv run python scripts/revenue_field_execution_deepening.py cascade-check

coverage-design-check:  ## D094: fail unless results/v3_design/coverage_sweep.json is what the script writes now
	uv run python scripts/v3_coverage_design.py build --check --workers $${WORKERS:-4}

seed521-overlay:  ## D099: rebuild results/v3x_seed521/REPORT.json (overlay x521.1 on 8001-8060 and the held-out 8101-8160; minutes; no API)
	uv run python scripts/v3x_overlay_report.py build --workers $${WORKERS:-4}

seed521-overlay-check:  ## D099: fail unless results/v3x_seed521/REPORT.json is what the script writes now
	uv run python scripts/v3x_overlay_report.py build --check --workers $${WORKERS:-4}

seed521-overlay-world:  ## D099: SEED=<n> OUT=<dir>: one EXPLORATORY overlay world, precheck and gate inside; not a pool world
	uv run python scripts/v3x_overlay.py generate --seed $(SEED) --out $(OUT)

seed521-adoption:  ## lane seed521-adoption-decision: rebuild results/v3x_seed521/ADOPTION.json (both registered designs x two generators x two engines; minutes; no API)
	uv run python scripts/v3x_adoption.py build --workers $${WORKERS:-2}

seed521-adoption-check:  ## fail unless results/v3x_seed521/ADOPTION.json is what the script writes now
	uv run python scripts/v3x_adoption.py build --check --workers $${WORKERS:-2}

seed521-adoption-status:  ## the verdicts by rule, and which migration files the tree holds now (writes nothing)
	uv run python scripts/v3x_adoption.py status

seed521-postanchor:  ## lane seed521-adoption-postanchor (D122): rebuild results/v3x_seed521/ADOPTION_POSTANCHOR.json (the adoption build with the registered runner's revenue input; minutes; no API)
	uv run python scripts/v3x_adoption_postanchor.py build --workers $${WORKERS:-2}

seed521-postanchor-check:  ## lane seed521-adoption-postanchor (D122): fail unless results/v3x_seed521/ADOPTION_POSTANCHOR.json is what the script writes now
	uv run python scripts/v3x_adoption_postanchor.py build --check --workers $${WORKERS:-2}

seed521-migration:  ## lane seed521-overlay-implementation (D121): rebuild results/v3x_seed521/migration/REPORT.json (scripted floors under the frozen and the patched engine, the drafted gate patch; minutes; no API)
	uv run python scripts/v3x_migration_check.py build --workers $${WORKERS:-4}

seed521-migration-check:  ## lane seed521-overlay-implementation (D121): fail unless results/v3x_seed521/migration/REPORT.json is what the script writes now
	uv run python scripts/v3x_migration_check.py build --check --workers $${WORKERS:-4}

seed521-pinned-tests:  ## lane seed521-overlay-implementation (D121): run the suite against a patched scratch copy of src/ and rewrite migration/gen3_draft/PINNED_TESTS.json (two full suite runs)
	OMP_THREAD_LIMIT=$${OMP_THREAD_LIMIT:-1} uv run python scripts/v3x_migration_check.py pinned

seed521-anchor-cause:  ## lane d110-anchor-contradiction-correction: rebuild results/v3x_seed521/ANCHOR_CAUSE.json (frozen worlds of both registered designs, priced under each revenue field; minutes; no API; ADOPTION.json is not rebuilt)
	uv run python scripts/v3x_adoption_anchor.py build --workers $${WORKERS:-2}

seed521-anchor-cause-check:  ## fail unless results/v3x_seed521/ANCHOR_CAUSE.json is what the script writes now
	uv run python scripts/v3x_adoption_anchor.py build --check --workers $${WORKERS:-2}

seed521-lineage:  ## lane seed521-adoption-rootcause (D152): rebuild results/v3x_seed521/ADOPTION_LINEAGE.json, docs/V3X_SEED521_LINEAGE.md and the draft patch (both designs under both generators in memory, the reached worlds through the adoption child; about a minute; no API; nothing is applied)
	uv run python scripts/v3x_adoption_lineage.py build

seed521-lineage-check:  ## lane seed521-adoption-rootcause (D152): fail unless the artifact, its rendering and the draft patch are what the script writes now, and scripts/v3x_adoption.py is still the file its protocol hashes
	uv run python scripts/v3x_adoption_lineage.py build --check

seed521-lineage-patch:  ## lane seed521-adoption-rootcause (D152): print the correction draft for scripts/v3x_adoption.py (not applied; applying it needs the owner's dated entry and a new protocol)
	@uv run python scripts/v3x_adoption_lineage.py patch

seed521-owner-package:  ## lane seed521-lineage-migration-package (D162): rebuild results/v3x_seed521/OWNER_PACKAGE.json and docs/V3X_SEED521_OWNER_PACKAGE.md (both whole designs twice through the adoption build, both migration paths in a scratch clone, the attacks; ten minutes or more; no API; nothing is applied)
	uv run python scripts/v3x_seed521_owner_package.py build --workers $${WORKERS:-2}

seed521-owner-check:  ## lane seed521-lineage-migration-package (D162): read-only; the package, its rendering and the protocol draft are what the script writes, the attacks give the recorded outcomes, and no draft is applied without a valid owner decision on file
	@uv run python scripts/v3x_seed521_owner_package.py check

seed521-owner-rehearse:  ## lane seed521-lineage-migration-package (D162): walk both migration paths forward and back in a scratch clone and print the steps (about two minutes; this tree is not written)
	@uv run python scripts/v3x_seed521_owner_package.py rehearse

seed521-owner-status:  ## lane seed521-lineage-migration-package (D162): the state of the owner's decision and what is applied in this tree (writes nothing)
	@uv run python scripts/v3x_seed521_owner_package.py status

seed521-rehearsal:  ## lane seed521-rootcause-owner-rehearsal (D174): rebuild results/v3x_seed521/OWNER_REHEARSAL.json and docs/V3X_SEED521_OWNER_REHEARSAL.md (the lineage ledger, `run` and `execute` on the same cases in a scratch clone, the P_patch build of record there; about ten minutes; no API; nothing is applied here)
	uv run python scripts/v3x_seed521_owner_rehearsal.py build --workers $${WORKERS:-2}

seed521-rehearsal-check:  ## lane seed521-rootcause-owner-rehearsal (D174): read-only; the artifact, its rendering and the hashed files are what they were, the ledger read again gives the same links, and nothing is applied or decided in this tree
	@uv run python scripts/v3x_seed521_owner_rehearsal.py check

seed521-owner-preflight:  ## lane seed521-rootcause-owner-rehearsal (D174): OPTION=<K_keep|P_patch|G_adopt_gen3|W_withdraw> [ROLLBACK=1]: go / no_go for the owner's choice, with every reason; writes nothing; exit 2 on no_go
	@uv run python scripts/v3x_seed521_owner_rehearsal.py preflight --option $(OPTION) $(if $(ROLLBACK),--rollback,)

seed521-owner-execute:  ## lane seed521-rootcause-owner-rehearsal (D174): OPTION=<...> [ROLLBACK=1]: the preflight, then the step, then a reading of the tree; refuses without a committed owner file and an entry that carries its lines
	@uv run python scripts/v3x_seed521_owner_rehearsal.py execute --option $(OPTION) $(if $(ROLLBACK),--rollback,)

seed521-remediation:  ## lane seed521-rootcause-remediation-prototype (D182): rebuild results/v3x_seed521/remediation/REPORT.json and docs/V3X_SEED521_REMEDIATION.md (eight candidate corrections, one cause at a time, on four pools in memory; about twelve minutes with two workers; no API; nothing is applied)
	uv run python scripts/v3x_seed521_remediation.py build --workers $${WORKERS:-2}

seed521-remediation-check:  ## lane seed521-rootcause-remediation-prototype (D182): read-only, seconds; the report, its protocol and its rendering agree, the verdicts are what the rule returns, and seed 521 built now reads as the report says
	@uv run python scripts/v3x_seed521_remediation.py check

seed521-remediation-build-check:  ## lane seed521-rootcause-remediation-prototype (D182): rebuild every pool and fail on drift (minutes)
	uv run python scripts/v3x_seed521_remediation.py build --check --workers $${WORKERS:-2}

seed521-blast-radius:  ## lane seed521-remediation-negative-result-deepening (D198): rebuild results/v3x_seed521/blast_radius/REPORT.json and docs/V3X_SEED521_BLAST_RADIUS.md (two worlds in memory, every committed row on them priced, the registered analysis on three scratch copies of the merged file; minutes, one process; no API; nothing is applied)
	uv run python scripts/v3x_seed521_blast_radius.py build

seed521-blast-radius-check:  ## lane seed521-remediation-negative-result-deepening (D198): read-only, no world built; the report, its protocol and its rendering agree, the verdict is what the rule returns, and every committed row named is priced again from the report's payload
	@uv run python scripts/v3x_seed521_blast_radius.py check

seed521-blast-radius-build-check:  ## lane seed521-remediation-negative-result-deepening (D198): rebuild and fail on drift (minutes)
	uv run python scripts/v3x_seed521_blast_radius.py build --check

seed521-owner-readiness:  ## lane seed521-owner-decision-implementation-readiness: rebuild results/v3x_seed521/owner_readiness/REPORT.json and docs/V3X_SEED521_OWNER_READINESS.md (each option decided, carried out, taken back, committed and reverted in one scratch clone with a battery of checks after every step; the drafted engine on the two worlds D198 priced; minutes, one process; no API; nothing is applied here)
	uv run python scripts/v3x_seed521_owner_readiness.py build

seed521-owner-readiness-check:  ## lane seed521-owner-decision-implementation-readiness: read-only, seconds, no clone and no world; the report, its protocol, its rendering, the pins and every pointer into a committed artifact agree, no option is chosen and nothing is applied or decided in this tree
	@uv run python scripts/v3x_seed521_owner_readiness.py check

seed521-owner-readiness-build-check:  ## lane seed521-owner-decision-implementation-readiness: walk the clone again and fail on drift (minutes)
	uv run python scripts/v3x_seed521_owner_readiness.py build --check

seed521-decision-consequence:  ## lane seed521-decision-consequence-science (D230): rebuild results/v3x_seed521/decision_consequence/REPORT.json and docs/V3X_SEED521_DECISION_CONSEQUENCE.md from the committed seed-521 artifacts (seconds, read-only inputs; no world, clone, provider, network, patch or owner decision)
	uv run python scripts/v3x_seed521_decision_consequence.py build

seed521-decision-consequence-check:  ## lane seed521-decision-consequence-science (D230): read-only, seconds; the consequence report and rendering are what the script writes, every evidence pointer resolves, the negative result is preserved and nothing is adopted or decided
	@uv run python scripts/v3x_seed521_decision_consequence.py check

seed521-execution-readiness:  ## lane seed521-owner-implementation-readiness (D239): rebuild results/v3x_seed521/execution_readiness/REPORT.json and docs/V3X_SEED521_EXECUTION_READINESS.md from the committed seed-521 artifacts (seconds, read-only inputs; no world, clone, provider, network, patch or owner decision)
	uv run python scripts/v3x_seed521_execution_readiness.py build

seed521-execution-readiness-check:  ## lane seed521-owner-implementation-readiness (D239): read-only, seconds; the execution inventory, guard-neutral repair plan, missing-evidence matrix and consequence pointers are current, the negative result is preserved and nothing is applied or decided
	@uv run python scripts/v3x_seed521_execution_readiness.py check

repro: validate repro-v22 repro-pool  ## everything a fresh clone can check without an API key

spec:        ## extract spec tables from vendored sources
	uv run python scripts/extract_spec.py

sync:        ## install deps
	uv sync --extra dev

sync-all:    ## every extra — uv sync is exact; a lone --extra strips the rest
	uv sync --all-extras

validate: lint test privacy-gate provenance-gate  ## the exit condition

lint:
	uv run ruff check src tests scripts

test:
	uv run pytest

generate:    ## generate one clean world (determinism demo)
	uv run malha generate --seed 42 --out results/generated/seed42

verify:      ## run the verifier stack on the last generated world
	uv run malha verify results/generated/seed42

privacy-gate:  ## fail if private material leaked outside docs/private
	@test ! -d docs/private || (echo "docs/private must stay untracked" && git ls-files docs/private | grep -q . && exit 1 || exit 0)
	@uv run python scripts/scrub_provider_ids.py --check
	@uv run python scripts/release_gate.py keys
	@uv run python scripts/release_gate.py privacy

provenance-gate:  ## tag audit: recorded hashes match the tree; PROVENANCE.md, the paper and .zenodo.json say what it observed; prereg-v3 proof and wording (D083); object bundle and remote anchor (D093); complete closure of the tag and its push verdict (D103); the owner's package, decision file and observations (D117); the execution pack: object by hand, the owner's command, no program that pushes or tags, where the records stand (D139); the push / no-push certificate, a second reading that imports none of those scripts (D153); the owner's execution packet: the three records read together, the decision matrix and the negative controls (D180); the certificate reads the earlier tags and the decision file's keys, the gate compares the packet with the records, the operator checklist (D195)
	@uv run python scripts/release_gate.py tags --check
	@uv run python scripts/provenance_consistency.py check
	@uv run python scripts/prereg_v3_proof.py verify --check
	@uv run python scripts/prereg_v3_remote_anchor.py check
	@uv run python scripts/prereg_v3_closure.py check
	@uv run python scripts/prereg_v3_owner_package.py check
	@uv run python scripts/prereg_v3_execution_pack.py check
	@uv run python scripts/prereg_v3_execution_certificate.py check
	@uv run python scripts/prereg_v3_owner_packet.py check

prereg-v3-owner-package:  ## D117: rebuild the owner's package for the unpushed prereg-v3 tag (hash list, choices, checks); writes two files, touches no remote
	uv run python scripts/prereg_v3_owner_package.py build --write

prereg-v3-owner-check:  ## D117: offline; the package and its document are what the tree gives, and a tag reported on the remote has an owner decision on file
	uv run python scripts/prereg_v3_owner_package.py check

prereg-v3-preflight:  ## D117: before a push of the recorded tag; reads the remote, rebuilds the tag in a scratch directory; exit 0 go, 2 no-go; pushes nothing
	uv run python scripts/prereg_v3_owner_package.py preflight --remote origin

prereg-v3-postflight:  ## D117: read the remote again: is the tag there, is it the recorded object, did another registration tag move; writes nothing to the remote
	uv run python scripts/prereg_v3_owner_package.py postflight --remote origin

prereg-v3-execution-pack:  ## D139: rebuild the execution pack for the unpushed prereg-v3 tag (object, the owner's command, guard, migration state, rollback); writes two files, touches no remote
	uv run python scripts/prereg_v3_execution_pack.py build --write

prereg-v3-execution-check:  ## D139: offline; the pack is what the tree gives, the recorded objects hash to their identifiers, no program of the tree runs a push or makes a tag, the records do not disagree
	uv run python scripts/prereg_v3_execution_pack.py check

prereg-v3-verify-object:  ## D139: the recorded tag object byte for byte, without git; REPO=<dir> compares a git repository with it; exit 0 or 2
	uv run python scripts/prereg_v3_execution_pack.py verify-object $(if $(REPO),--repo $(REPO),)

prereg-v3-stage:  ## D139: preflight, the tag rebuilt into INTO=<empty dir> with the guard hook installed; reads the remote, pushes nothing; exit 0 go, 2 no-go
	uv run python scripts/prereg_v3_execution_pack.py stage --into $(or $(INTO),/tmp/prereg-v3-staged) --remote origin

prereg-v3-certificate:  ## D153: rebuild the push / no-push certificate for the unpushed prereg-v3 tag (object, commit, frozen text, migration state, rollback, command, verdict); writes two files, touches no remote
	uv run python scripts/prereg_v3_execution_certificate.py build --write

prereg-v3-certificate-check:  ## D153: offline; the certificate is what the tree gives and no section fails (a no_push verdict is not a failure); git's own hashing agrees where git is there
	uv run python scripts/prereg_v3_execution_certificate.py check

prereg-v3-certificate-gate:  ## D153: the verdict as an exit code: 0 push permitted by the records, 2 no_push, 1 the certificate is not valid; pushes nothing
	uv run python scripts/prereg_v3_execution_certificate.py gate

prereg-v3-observe:  ## D153: read the tags of the remote and record the reading (a read; nothing is sent); rebuild the certificate after it
	uv run python scripts/prereg_v3_execution_certificate.py observe --remote origin --write

prereg-v3-packet:  ## D180: rebuild the owner's execution packet (the three records read together, the decision matrix and the negative controls run in scratch copies, the owner's steps); D195: and the operator checklist; writes three files, touches no remote
	uv run python scripts/prereg_v3_owner_packet.py build --write

prereg-v3-packet-check:  ## D180: offline; the packet is what the tree gives, the three records agree, every matrix cell is what the rule expects and every negative control is stopped
	uv run python scripts/prereg_v3_owner_packet.py check

prereg-v3-packet-gate:  ## D180: the packet's verdict as an exit code: 0 push permitted by the records, 2 no push, 1 stop (a record is not valid or a registration tag moved); D195: the packet's state is compared with the records, and a permitted push also needs a go of the last 24 hours, observed from this history, with the records committed; pushes nothing
	uv run python scripts/prereg_v3_owner_packet.py gate

BASE ?=
frozen-gate:  ## D111: frozen files and sealed inputs unchanged against every base of results/provenance/frozen_bases.json (the last is the previous integrated head); BASE=<ref> adds one
	@uv run python scripts/frozen_base.py gate $(if $(BASE),--base $(BASE),)
	@uv run python scripts/append_only_gate.py gate
	@uv run python scripts/decision_metadata.py gate
	@uv run python scripts/decision_metadata.py check

append-only-gate:  ## D135: docs/DECISIONS.md, the run journal and the list of frozen bases begin with what every listed base holds, at HEAD and at every commit since the previous integrated head; new decision headings are numbered on, dated, and state a reversal (also run by frozen-gate)
	@uv run python scripts/append_only_gate.py gate

decision-metadata:  ## D170: write results/provenance/decision_metadata.json and docs/DECISION_METADATA.md, the numbers and dates of the decision headings at the pinned wave-10 head read against the log and the commits that wrote them (post hoc; no entry is edited)
	@uv run python scripts/decision_metadata.py build

decision-metadata-check:  ## D170: same reading of the pinned commit; write nothing; fail unless the committed record and its rendering are what the script writes
	@uv run python scripts/decision_metadata.py check

decision-metadata-gate:  ## D170: the working tree; a new decision entry dated before the latest date above it, or after the UTC day of the commit that writes its heading, fails; the findings above the audited length are exactly the record's (also run by frozen-gate, with the check)
	@uv run python scripts/decision_metadata.py gate
	@uv run python scripts/decision_metadata.py check

decision-merge-order:  ## D170: REFS="<lane ref> ..."; the order of merges that keeps the decision dates from decreasing, and any lane no order can place
	@uv run python scripts/decision_metadata.py order $(REFS)

export-check:  ## plan the slim snapshot (same engine as `release`) and gate its bytes; writes nothing
	@uv run python scripts/export_release_snapshot.py --check

fresh-clone-check:  ## clone HEAD into a temp dir and run bootstrap, validate, repro-v22, repro-pool there
	bash scripts/fresh_clone_check.sh

RELEASE_REF ?= HEAD
RELEASE_LABEL ?= dev
release:     ## deterministic public bundles + slim snapshot + checksums + index from a commit; uploads nothing
	uv run python scripts/build_release.py build --ref $(RELEASE_REF) --label $(RELEASE_LABEL) --out dist/release

release-check:  ## verify the release in dist/release against its own manifest
	uv run python scripts/build_release.py verify --dir dist/release

release-index:  ## rebuild the committed index release/$(RELEASE_LABEL)/ from RELEASE_REF; commit it afterwards
	uv run python scripts/build_release.py build --ref $(RELEASE_REF) --label $(RELEASE_LABEL) --out dist/release --index release/$(RELEASE_LABEL)

arxiv-package:  ## build the arXiv source package twice, compile it standalone, write paper/arxiv/MANIFEST.json; submits nothing
	uv run python scripts/verify_arxiv_package.py

arxiv-check:  ## same verification, then fail unless the package equals the committed manifest
	uv run python scripts/verify_arxiv_package.py --check

paper-pdf:  ## build the paper in scratch and atomically replace the two committed PDFs; writes no report
	uv run python scripts/paper_preflight.py --write-pdf

paper-preflight:  ## D085: build the paper, check metadata, macros, navigation, package and layout; write paper/arxiv/PREFLIGHT.json
	uv run python scripts/paper_preflight.py

paper-preflight-check:  ## D085: same checks, then fail unless the report equals the committed one
	uv run python scripts/paper_preflight.py --check

HF_REF ?= HEAD
HF_OUT ?= dist/hf/malha-v2.2
HF_INDEX ?= release/hf-v2.2
hf-artifacts:  ## v2.2 Hugging Face folder + manifest + checksums from a commit; uploads nothing
	uv run python scripts/build_hf_artifacts.py build --ref $(HF_REF) --out $(HF_OUT) --index $(HF_INDEX)

hf-check:    ## verify the built folder against its manifest and the committed index
	uv run python scripts/build_hf_artifacts.py verify --dir $(HF_OUT) --index $(HF_INDEX)

hf-plan:     ## dry-run upload plan against the public remote state, with the CLI syntax check; uploads nothing
	uv run python scripts/build_hf_artifacts.py upload --dir $(HF_OUT) --index $(HF_INDEX) --check-cli

GH_INDEX_LABEL ?= v22-exploratory
hf-fresh:    ## D095, D113: do the committed indexes describe the source of HEAD? Later layers (cross-gzip, CI receipts) are listed, not counted; prints the verdict of `make release-order`, which is the authority, and whether a credential is present
	@uv run python scripts/release_ordering.py fresh $(HF_FRESH_FLAGS)

release-refresh:  ## rebuild both committed indexes from HEAD and re-plan against the remotes; commit release/ afterwards; refuses stale lane-tier evidence before choosing the source commit
	@test -z "$$(git status --porcelain -- . ':!release')" || (echo "commit or stash changes outside release/ first: the indexes are built from HEAD" && exit 1)
	@uv run python scripts/lane_check_tier.py --check
	$(MAKE) release-index RELEASE_REF=HEAD RELEASE_LABEL=$(GH_INDEX_LABEL)
	uv run python scripts/build_release.py verify --dir dist/release --index release/$(GH_INDEX_LABEL)
	$(MAKE) hf-artifacts HF_REF=HEAD
	$(MAKE) hf-check hf-plan

hf-publish:  ## the one command (D095, D107, D113): refuses a head that is not closed (make release-order); then rebuild from the index's commit, check, plan, upload if credentials are present; exits 3 without them; --allow-stale only rehearses (needs --dry-run); a publish that is not a dry run starts with `make hf-viewer-loadability-gate`
	@case "$(HF_PUBLISH_FLAGS)" in *--dry-run*) ;; *) uv run python scripts/hf_viewer_loadability.py gate ;; esac
	uv run python scripts/release_ordering.py publish --dir $(HF_OUT) --index $(HF_INDEX) $(HF_PUBLISH_FLAGS)

hf-offline-proof:  ## D114, D156 (step 3b of the closing order): build the folder twice, audit it against git without the builder's verify, replay the dry run, run the stale-state rows; uploads nothing
	uv run python scripts/hf_offline_proof.py measure --index $(HF_INDEX) $(HF_OFFLINE_PROOF_FLAGS)

hf-remote-compare:  ## D129: read both public remotes again, without a token, and say whether they are still as the committed plan recorded them; writes nothing; exit 0 unchanged, 1 moved, 2 not read
	@uv run python scripts/hf_remote_compare.py --index $(HF_INDEX) $(HF_REMOTE_COMPARE_FLAGS)

hf-offline-proof-check:  ## D114: re-derive the verdicts of the committed receipt and run the stale-state rows again; fails if a builder script changed since
	@uv run python scripts/hf_offline_proof.py check --rerun

hf-readiness:  ## D140: read the index, the plan, the cross-gzip receipt and the offline proof together; builds and contacts nothing; exit 0 consistent, 1 stale (names the next command), 2 two files cannot both be true
	@uv run python scripts/hf_readiness.py check

hf-readiness-attacks:  ## D140, D146: apply each stale-release mutation to a copy of the committed files in memory; exit 0 only if every attack is refused and every control, started from a state its row reads otherwise, is accepted
	@uv run python scripts/hf_readiness.py attacks

hf-commands:  ## D140: print each planned command with what it writes and the credential it needs; runs none of them
	@uv run python scripts/hf_readiness.py commands

publication-evidence-package:  ## D277: build the credential-bound GitHub/HF publication evidence package; uploads nothing, contacts no external host, reads no credential
	uv run python scripts/publication_evidence_package.py build

publication-evidence-package-check:  ## D277: read-only fixed-point-safe integrity check of the committed publication evidence package; freshness is `check --current`
	@uv run python scripts/publication_evidence_package.py check

HF_GATE_FLAGS ?=
hf-upload-gate: hf-viewer-loadability-gate  ## after the viewer gate (the card says which `datasets` version its line needs); D140: go / no-go on this machine: files consistent, head closed, built folder audited, credential already present; asks for none; exit 0 ready, 3 ready without a credential, 2 not ready
	@uv run python scripts/hf_readiness.py gate --dir $(HF_OUT) $(HF_GATE_FLAGS)

release-order:  ## D107, D113: the verdict for a release head, and the only one: where HEAD stands in the closing order (index, preflight, cross-gzip receipt, offline proof, CI receipts) and the next command; exit 0 only when closed
	@uv run python scripts/release_ordering.py status

release-order-check:  ## D107: what holds on any branch: the layers are disjoint, the layer files name one commit, no prose claims a publish (also in the test suite)
	@uv run python scripts/release_ordering.py invariants

release-close:  ## D107: at a head where every layer holds, dry-run the publish against the public remotes and write results/ci/RELEASE_CLOSURE.json; uploads nothing; commit results/ci/ afterwards
	uv run python scripts/release_ordering.py close $(RELEASE_CLOSE_FLAGS)

release-closure-check:  ## D107: fail unless HEAD is closed and the committed closure record is about its contents
	@uv run python scripts/release_ordering.py check

CLOSURE_WAVE ?=
CLOSURE_FLAGS ?=
closure-plan:  ## D133: where HEAD stands in the D107 closing order, step by step, with the command and the commit paths of the next one; runs, writes and commits nothing; exit 0 only when every step holds
	@uv run python results/ci/closure_runbook.py plan $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),) $(CLOSURE_FLAGS)

closure-run:  ## D133: walk the D107 closing order from where HEAD stands until closed (0), refused (2) or blocked on a push, a token or a hosted run (3); one commit per step, of that step's paths only; resumable; CLOSURE_FLAGS=--push lets it push
	uv run python results/ci/closure_runbook.py run --apply $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),) $(CLOSURE_FLAGS)

closure-verify:  ## D133: the gates of a closed head, one after the other (release-closure-check, ci-receipt-check-all, fresh-receipt-check, ci-archive-check, slot-transition-gate (D190), skip-profile-check (D166), lane-check-tier-closed (D202), evidence-atomicity-gate (D178), final-head-tests-gate since D168, the tests that can read results/ci/ (D167, slot-tier), the wave's closing record); writes nothing in the tree
	uv run python results/ci/closure_runbook.py verify $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),)

CLOSURE_SESSION ?=
closure-fixedpoint-plan:  ## D148: the D133 order as a fixed point, read only: guards, ledger, report stanza, walk, the runbook's steps, the pushed-head entry and its push, the outcome, the tail on origin (D155); exit 0 only when a further run would do nothing
	@uv run python results/ci/closure_fixedpoint.py plan $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),) $(CLOSURE_FLAGS)

closure-fixedpoint-run:  ## D148: CLOSURE_SESSION=<name>: walk the order under a lease one integrator holds; a failed command is a ledger row with what it left in the slot, kept as failed evidence; the pushed-head entry is derived and entered once; a call that stops inside a walk is a row (D155), and a call that was killed is a row written by the next one (D169); closed (0), refused (2), blocked (3); CLOSURE_FLAGS=--push lets it push, the last commits included
	uv run python results/ci/closure_fixedpoint.py run --apply $(if $(CLOSURE_SESSION),--session $(CLOSURE_SESSION),) $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),) $(CLOSURE_FLAGS)

closure-fixedpoint-check:  ## D148: fail unless HEAD is the fixed point on the exact branch/ref of the wave (the refusal names both): every step holds, the ledger is a chain, every committed version of it is a prefix of it and its failed evidence is committed as named (D169), the outcome file is its rendering and about these contents, the report carries the stanza, origin holds HEAD itself (D155); reads only (and origin)
	@uv run python results/ci/closure_fixedpoint.py check $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),) $(CLOSURE_FLAGS)

closure-stopped-calls-posthoc-check:  ## D155, POST HOC: the record of the wave-9 closing calls that stopped and are in no ledger row is well formed and beside the ledger it names; STOPPED_LOGS=<dir> derives it again from the integrator's captures, which are outside the repository
	@uv run python scripts/closure_stopped_calls_posthoc.py check $(if $(STOPPED_LOGS),--logs $(STOPPED_LOGS),)

closure-fixedpoint-stanza:  ## D148: print the closing-outcome stanza the wave's integration report must carry in its source commit
	@uv run python results/ci/closure_fixedpoint.py stanza $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),)

closure-step-semantics:  ## D226, POST HOC: write the machine-readable migration reading of step_failed closure-ledger rows beside the append-only ledger; rewrites no ledger row, outcome or receipt
	uv run python scripts/closure_step_semantics.py write --wave w15

closure-step-semantics-check:  ## D226, POST HOC: fail unless the committed step-failure semantics artifacts are recomputed from the ledger and evidence; a bare step_failed row or exit code is never completed-red evidence
	@uv run python scripts/closure_step_semantics.py check --wave w15

closure-endgame-plan:  ## D249: print the safe closure-endgame ordering from the red open wave state, recomputed from git; runs no close and writes nothing
	@uv run python results/ci/closure_endgame.py plan --wave w17

closure-endgame-build:  ## D249: write results/ci/closure_endgame/w17/ (the ordering artifact and operator commands); refuses while the red-open start state or rehearsal is not as expected
	uv run python results/ci/closure_endgame.py write --wave w17

closure-endgame-check:  ## D249: fail unless the committed endgame ordering artifacts are what the script writes now, the red-run pin is present, and every rehearsal control is as expected; no network, no close (also in the test suite)
	@uv run python results/ci/closure_endgame.py check --wave w17

ci-receipt-closure-plan:  ## D272: print the exact CI-receipt closure ordering and wave-19 base diagnosis; runs no close, fetch or validation and writes nothing
	@uv run python results/ci/ci_receipt_closure.py plan

ci-receipt-closure-build:  ## D272: write the generated exact-CI-receipt closure ordering artifacts; never writes a receipt and does not regenerate the committed network dry-run observation
	uv run python results/ci/ci_receipt_closure.py write

ci-receipt-closure-check:  ## D272: fail unless the ordering artifacts are what the script writes now, the committed real dry-run metadata is internally bound to the exact wave-19 head/run/artifacts, and every rehearsal control is as expected; no network, no close (also in the test suite)
	@uv run python results/ci/ci_receipt_closure.py check

ci-receipt-closure-fetch-dry-run:  ## D272: validate the live exact hosted fetch for CI_BRANCH in memory only; writes no receipt; with OUT=<path>, writes validation metadata only (needs GITHUB_TOKEN)
	uv run python results/ci/ci_receipt_closure.py fetch-dry-run --branch $(CI_BRANCH) $(if $(OUT),--out $(OUT),)

HF_OTHER_PYTHON ?=
hf-cross-gzip:  ## D089: build the folder once per gzip implementation on this machine and record what moved; uploads nothing
	uv run python scripts/hf_cross_gzip.py measure --index $(HF_INDEX) $(foreach p,$(HF_OTHER_PYTHON),--other-python $(p))

hf-cross-gzip-check:  ## D089: re-derive the verdicts from the committed receipt; fails if the builder scripts changed since
	@uv run python scripts/hf_cross_gzip.py check

HF_DATASETS_VERSIONS ?= 3.6.0 4.0.0 4.6.1 4.7.0 4.8.0 4.8.5 5.2.0
hf-viewer-loadability:  ## post hoc: load the card's viewer configs, and three derived copies of each file a version stops on as controls, with each listed `datasets` version in an isolated environment, hub off, no token; writes results/release/hf_viewer_loadability.json and docs/HF_VIEWER_LOADABILITY.md; downloads wheels on first use; uploads nothing
	uv run python scripts/hf_viewer_loadability.py measure --index $(HF_INDEX) $(foreach v,$(HF_DATASETS_VERSIONS),--datasets $(v))

hf-viewer-loadability-check:  ## the static reading of the two config files and the derived copies made again, the verdicts and the versioned controls derived again, the note rendered again; installs and contacts nothing
	@uv run python scripts/hf_viewer_loadability.py check

hf-viewer-loadability-gate:  ## reads the committed card: exit 0 when no measured version failed, or the controls hold and the card carries the builder's block naming the lowest `datasets` version that loads; exit 1 otherwise (INDEX PENDING until `make release-refresh` when the index predates the block); 2 when the check fails; not part of validate (the index is rebuilt after every source change); a prerequisite of hf-upload-gate and of an hf-publish that is not a dry run
	@uv run python scripts/hf_viewer_loadability.py gate

CI_TIER ?= full
ci-receipt:  ## D080: run every step of CI_TIER (validate|repro|extended|full) separately, never stop at a failure, write results/ci/validation_receipt.json
	uv run python scripts/ci_validate.py run --tier $(CI_TIER)

ci-receipt-check:  ## D080: fail unless the committed receipt is green and is about the contents of HEAD
	@uv run python scripts/ci_validate.py check

ci-receipt-check-all:  ## same, and fail when the local receipt or the receipt of a hosted job is absent
	@uv run python scripts/ci_validate.py check --require-all

ci-archive-check:  ## D112: the archived receipts of earlier waves are the blobs history has, each closing record is the rendering of its own commit's receipts, and results/ci/README.md, INDEX.json and the per-wave READMEs are the rendering; a wave with no closing run (D134) has neither a record nor a receipt added afterwards; never about HEAD
	@uv run python results/ci/receipt_index.py --check

release-records:  ## D171: rebuild the ledger of closing records (results/audit/release_records/LEDGER.json and .md) from git, results/ci/INDEX.json and the stored reading of the remote; offline, moves no branch, writes no record or receipt
	uv run python scripts/release_record_ledger.py build

release-records-check:  ## D171: the ledger is its rendering; a wave without a closing record has none in the tree; an owner decision on file is one the ledger offers; no wave branch in the stored reading moved without one; prose that names a record the tree does not hold says so or is a pinned old sentence (exit 2 a rule fails, 3 the clone lacks a commit)
	@uv run python scripts/release_record_ledger.py check

w11-adversarial-audit:  ## D179: rebuild the audit of the pushed wave-11 head from git and the stored files (the hosted run of that commit, the note of the killed closing call, the owner-decision control); writes results/audit/w11_adversarial/AUDIT.json and AUDIT.md, no network
	uv run python scripts/w11_adversarial_audit.py build --write

w11-adversarial-audit-check:  ## D179: the record is its rendering and the stored receipts are the bytes the observation names; fails when an owner decision file is in the working tree and in no commit, or was added by a merge commit or beside other paths; prints that no program shows who wrote one (also in the test suite)
	@uv run python scripts/w11_adversarial_audit.py check

w12-adversarial-audit:  ## D199: rebuild the audit of the wave-12 integrated head from git and committed artifacts (conflict marker lines of the decision log, the H5 sentences of README.md and llms.txt, the semantic reference level at the lower end of its counts); writes results/audit/w12_adversarial/AUDIT.json and AUDIT.md, no network
	uv run python scripts/w12_adversarial_audit.py build --write

w12-adversarial-audit-check:  ## D199: write nothing; fails on a conflict marker line the audited head did not hold, on an H5 sentence the artifacts no longer say, and on a record that is not its rendering (also in the test suite)
	@uv run python scripts/w12_adversarial_audit.py check

h5-first-read-wording:  ## D206/D215/D235 (verifier not_resolved wording findings): write results/audit/h5_first_read_wording/wording.json, the H5 clauses of the README's first screen, llms.txt, the paper, the blog, the release metadata and the copy-ready abstract field as the decision fields of results/v22/h5_decomposition.json and of the date-floor counterfactual derive them (a not_resolved contrast is worded "not resolved in either direction", never "not cheaper"); reads committed files only
	uv run python scripts/h5_first_read_wording.py build --write

h5-first-read-wording-check:  ## D206/D215/D235: write nothing; fails when a derived clause is absent, when a word of direction stands outside a derived clause or an anchored paper/blog window, when release metadata or the copy-ready abstract field carries directional wording for the unresolved contrast, when the v2.2 line does not carry the figures of the two unresolved slices, when a paper/blog interval is not the artifact's, or when the record is not current (also in the test suite)
	@uv run python scripts/h5_first_read_wording.py check

h5-wording-qualification:  ## D207: rebuild the record of the "date format, not wording" sentences of the paper, the blog, README.md, llms.txt and docs/HANDOFF.md and of what qualifies each (post hoc; fields of the committed H5 split and cross); writes results/audit/h5_wording_qualification/AUDIT.json and AUDIT.md, no network
	uv run python scripts/h5_wording_qualification.py build --write

h5-wording-qualification-check:  ## D207: write nothing; fails on such a sentence in no listed anchor, on a listed sentence or qualifier that is gone, misplaced or typed with a figure, on a clause the artifacts no longer say, on a paper/malha.pdf without the qualification (read when pdftotext is present), and on a record that is not its rendering (also in the test suite)
	@uv run python scripts/h5_wording_qualification.py check

w13-adversarial-audit:  ## D210: rebuild the audit of the wave-13 integrated head from git, committed artifacts and the stored observation of its hosted run (every attempt, the artifacts held twice under one name, the census and the closing order, the README sentence of the slice without the date-format class, the probes); writes results/audit/w13_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w13_adversarial_audit.py build --write

w13-adversarial-audit-check:  ## D210: write nothing; fails on a stored final-head run that was re-run and whose attempts are in no file, on a census that reads results/ci/ again, on the README sentence the field does not say, on a probe refused at the record and accepted now, and on a record that is not its rendering (also in the test suite)
	@uv run python scripts/w13_adversarial_audit.py check

w13-unaggregated-checks: final-head-local-check final-head-export-rehearsal-check repro-pool-env-check repro-pool-controls fp-adjudication-absence-check revenue-field-deepening-check revenue-field-no-adoption w12-adversarial-audit-check w13-adversarial-audit-check  ## D210: the lane checks the wave-13 verifier found in no aggregate gate (not blocking, 7), as one target; in no tier and not in make validate (minutes: the deepening check rebuilds)

w14-adversarial-audit:  ## D221: rebuild the audit of the wave-14 integrated head from git, committed artifacts, the stored observation of its final hosted run and the two final-head export blobs carried out of remote refs (fixed-point scope, red intermediate accounting, container limits, generated-artifact staleness, wording-gate boundaries, accepted-checkpoint loopholes); writes results/audit/w14_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w14_adversarial_audit.py build --write

w14-adversarial-audit-check:  ## D221: write nothing; fails when either committed export blob is absent, altered, inconsistent or of the wrong verdict, when the stored final hosted observation does not fit the green export row, when the red-run accounting changes silently, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w14_adversarial_audit.py check

w15-adversarial-audit:  ## D231: rebuild the audit of the wave-15 integrated head from git, committed artifacts, the committed final-run API observation and the final-head export blob carried out of its remote ref (receipt identity, fixed-point row wording, lane-check coverage, container limits, metadata wording and owner-package gaps); writes results/audit/w15_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w15_adversarial_audit.py build --write

w15-adversarial-audit-check:  ## D231: write nothing; fails when the committed export blob is absent, altered or inconsistent, when the final hosted observation is not green exact-head evidence with matching artifact digests, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w15_adversarial_audit.py check

w16-adversarial-audit:  ## D236: rebuild the audit of the wave-16 integrated head from git, committed artifacts and the committed final-run API observation (exact-head evidence, receipt identity, fixed-point scope, transport pins, lane-check coverage, container limits, metadata wording and owner-package gaps); writes results/audit/w16_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w16_adversarial_audit.py build --write

w16-adversarial-audit-check:  ## D236: write nothing; fails when the final hosted observation is not green exact-head evidence with matching artifact digests, when transport pins moved in the committed reading, when release metadata again carries directional unresolved-H5 wording, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w16_adversarial_audit.py check

w17-adversarial-audit:  ## D254: rebuild the audit of the wave-17 integrated head from git, the stored red final-head evidence and committed artifacts (hosted-red causality, stale generated evidence, skip/test integration, closure openness, lane coverage, container limits, H5 post hoc framing and owner evidence); writes results/audit/w17_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w17_adversarial_audit.py build --write

w17-adversarial-audit-check:  ## D254: write nothing; fails when the stored wave-17 final-head evidence is not exact-head red logical-test evidence, when an ENOSPC explanation is invented, when the owner-dossier dependency defect is hidden, when the small seed/skip/whitespace repairs regress, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w17_adversarial_audit.py check

w18-adversarial-audit:  ## D261: rebuild the audit of the wave-18 integrated head from git, the stored red final-head evidence, run-attempt evidence and committed artifacts (the exact five failures, red-run causality, stale release/paper/proof artifacts, closure and owner boundaries, frozen compliance and integration ordering omissions); writes results/audit/w18_adversarial/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w18_adversarial_audit.py build --write

w18-adversarial-audit-check:  ## D261: write nothing; fails when the stored wave-18 red evidence is not exact-head logical-test evidence, when an environmental explanation is invented, when stale generated artifacts or integration ordering omissions are hidden, when wave-17 closure or owner debt is claimed closed, when a frozen/sealed input moved, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w18_adversarial_audit.py check

w19-ready-verifier-audit:  ## D279: rebuild the audit of the ready wave-19 integrated head from git, committed artifacts and the committed hosted observations/receipt bytes (readiness scope, exact-head green evidence, portable red intermediate evidence, generated fixed points, closure/container/lane-tier limits, scientific and owner boundaries); writes results/audit/w19_ready_verifier/AUDIT.json and AUDIT.md, no network
	@uv run python scripts/w19_ready_verifier_audit.py build --write

w19-ready-verifier-audit-check:  ## D279: write nothing; fails when exact-head green hosted evidence or the red intermediate evidence is absent, altered, miscounted or overclaimed, when the release-source ancestor is misread as final-head evidence, when closure/container/lane/owner debt is claimed closed, when a frozen/sealed input moved, or when the record is not its rendering (also in the test suite)
	@uv run python scripts/w19_ready_verifier_audit.py check

release-records-status:  ## D171: print the ledger rows and the owner's choices; writes nothing
	@uv run python scripts/release_record_ledger.py status

release-records-observe:  ## D171: one `git ls-remote` of the hillclimb branches and tags into results/audit/release_records/remote_branch_survey.json; reads the remote, writes nothing to it
	uv run python scripts/release_record_ledger.py observe

lane-check-tier:  ## D202: the receipt tier of the check targets added since the wave-12 head: each member's recipe run to its end in the order of scripts/lane_check_tier.py, each exit code held to the one expected (a gate shut by design is expected shut); members open no file under results/ci/; a step of the extended tier; refuses (exit 2) a table `lane-check-tier-check` does not accept; writes nothing
	@uv run python scripts/lane_check_tier.py run --tier receipt

lane-check-tier-closed:  ## D202: the closed-head tier: the members that read results/ci/ and that an experiment saw hold at a receipt commit and at the closed head of the same wave; a gate of `make closure-verify`, before the gates that run the suite; writes nothing
	@uv run python scripts/lane_check_tier.py run --tier closed

lane-check-tier-plan:  ## D202: print every target added since the wave-12 head with where it runs (a tier, the suite, worker only) and why; runs nothing
	@uv run python scripts/lane_check_tier.py plan

lane-check-tier-probe:  ## D202: run each check target under the audit hook of D167 and write which files under results/ci/ its program opened (results/lane_check_tier/PROBE.json; ONLY="t1 t2" for some rows); minutes, one process; then `make lane-check-tier-build`
	uv run python scripts/lane_check_tier.py probe --write $(if $(ONLY),--only $(ONLY),)

lane-check-tier-experiment:  ## D202/D233: RECEIPT_COMMIT=<commit the receipts of a closed wave name> CLOSED_HEAD=<that wave's closed head>: run each check target in a scratch clone of each and write which hold at both and which flip; MERGE=1 merges a shard into the record of the same two commits; about those commits, never about HEAD; minutes, one process
	uv run python scripts/lane_check_tier.py experiment --receipt-commit $(RECEIPT_COMMIT) --closed-head $(CLOSED_HEAD) --write $(if $(ONLY),--only $(ONLY),) $(if $(MERGE),--merge,)

lane-check-tier-controls:  ## D202/D223/D233: negative controls on scratch files (order, no early stop, a shut gate that opens, a member that reads the slot, a member the closing writes move, a target with no row, a program changed after its probe, an aggregate as member, worker-only justification and promotion rules, experiment sharding and superseded program bytes, the wiring); seconds, no network
	@uv run python scripts/lane_check_tier.py controls

lane-check-tier-build:  ## D202/D223/D233: write results/lane_check_tier/TARGETS_AT_BASE.json from git, results/lane_check_tier/COVERAGE.json and docs/LANE_CHECK_TIER.md from the table and the records
	@uv run python scripts/lane_check_tier.py build

lane-check-tier-check:  ## D202/D223/D233: the static gate: every target added since the wave-12 head has a row, each tier member fits its tier by the committed probe and experiment records of current entry-program bytes, worker-only rows carry machine-checked justifications, the tiers are wired into the extended tier and closure-verify, the coverage artifact and document are the rendering; runs no member (also in the test suite)
	@uv run python scripts/lane_check_tier.py --check

lane-closedwave-debt-check:  ## D253: recompute the pinned wave-17 closed-wave non-applicability record from immutable git objects and byte-compare both committed files; runs no lane check and promotes nothing (also in the test suite)
	@uv run python scripts/lane_closedwave_debt.py check

lane-closedwave-readiness:  ## D263: write the pinned closed-wave lane-check completion readiness JSON and Markdown; runs no experiment and promotes nothing
	@uv run python scripts/lane_closedwave_readiness.py build

lane-closedwave-readiness-check:  ## D263: recompute the pinned readiness artifact and byte-compare both committed files; runs no experiment, scans no live close and promotes nothing (also in the test suite)
	@uv run python scripts/lane_closedwave_readiness.py check

lane-closedwave-readiness-scan:  ## D263: print a read-only live scan of the wave-17 closed-wave lane-check debt; writes nothing and never edits the lane-tier table or promotes a check
	@uv run python scripts/lane_closedwave_readiness.py scan --wave w17

lane-closedwave-experiment-plan:  ## D274: print the exact current-byte closed-wave experiment execution plan for CLOSEDWAVE_WAVE (default w17), or for explicit RECEIPT_COMMIT/CLOSED_HEAD; runs no check, writes nothing and promotes nothing
	@uv run python scripts/lane_closedwave_experiment.py plan --wave $(if $(CLOSEDWAVE_WAVE),$(CLOSEDWAVE_WAVE),w17) $(if $(RECEIPT_COMMIT),--receipt-commit $(RECEIPT_COMMIT),) $(if $(CLOSED_HEAD),--closed-head $(CLOSED_HEAD),)

lane-closedwave-experiment:  ## D274: only after the receipt-commit/closed-head pair validates and the debt target's recipe and entry-program bytes are current, run exactly the ready targets in the two scratch clones and write/merge the D202 experiment record; never edits the lane-tier table or promotes a check
	uv run python scripts/lane_closedwave_experiment.py run --wave $(if $(CLOSEDWAVE_WAVE),$(CLOSEDWAVE_WAVE),w17) --write --merge $(if $(RECEIPT_COMMIT),--receipt-commit $(RECEIPT_COMMIT),) $(if $(CLOSED_HEAD),--closed-head $(CLOSED_HEAD),)

slot-transition-check:  ## D190: results/ci/slot_transition/ is what git gives: for each archived wave the commit that added its archive, that each file is the blob of the slot commit there, that the slot was unchanged in its parent and that no record of a later wave was in that tree; waves from wave 11 on must hold, earlier ones are recorded as they are; wave 12 is recomputed as closed by wave 11's order; never about HEAD (also in the test suite)
	@uv run python results/ci/slot_transition.py --check

slot-transition-gate:  ## D190: the tree read: no receipt in the slot is the bytes of a stored or archived one, each names a commit that held the last archive, every record of a later wave was added by a descendant of the archive commit, wave 12 has no file of its own; a gate of `make closure-verify`; exits 2 on a head whose slot still holds the archived wave's receipts; reads only
	@uv run python results/ci/slot_transition.py gate

ci-archive-status:  ## D112: print which wave the top-level slot of results/ci/ holds and what the gate says of it at HEAD; writes nothing
	@uv run python results/ci/receipt_index.py status

FINAL_HEAD_WAVE ?= w8
ci-final-head:  ## D145: read the pinned hosted run of the last pushed commit of FINAL_HEAD_WAVE once and store it with its receipts under results/ci/final_head/<wave>/; all or nothing: refuses a run of another commit, a moved branch, a run or receipt that is not green, and receipts that do not reconcile with the slot receipts of that commit (needs GITHUB_TOKEN; exit 3 without one, 2 when refused)
	@uv run python results/ci/final_head_evidence.py fetch --wave $(FINAL_HEAD_WAVE)

ci-final-head-check:  ## D145: the stored hosted run of each pinned final head is green, is of that commit, its receipts are the stored bytes and reconcile with the slot receipts of that commit, whose own commit differs from it under results/ci/ only; from the stored files and git, no network. D157: a step of the extended and full tiers; a pinned run that is not stored is reported as pending while its wave is not archived and fails once it is (STRICT=1: fails while pending too); an archived wave from wave 8 on without a pin fails
	@uv run python results/ci/final_head_evidence.py check $(if $(STRICT),--require-stored,)
	@uv run python results/ci/final_head_tests.py check $(if $(STRICT),--require-stored,)

final-head-tests-run:  ## D168: the whole suite at HEAD (the command of the `test` step), refused unless the tree is HEAD in every path, results/ci/ included; appends a row to <git dir>/final-head-tests/<commit>.jsonl; exit 0 green, 1 red, 2 refused. Long: run it once, after the last commit of the closing order and before `make closure-verify`
	@uv run python results/ci/final_head_tests.py run

final-head-tests-observe:  ## D168: the hosted run of HEAD and the receipts its jobs uploaded, as a row in the git directory (needs GITHUB_TOKEN; exit 0 green, 1 red, 2 refused, 3 without a token or while the run has not ended)
	@uv run python results/ci/final_head_tests.py observe

final-head-tests-gate:  ## D168: the last full run of the test tier recorded for exactly HEAD is green, the tree is that commit, and it collected what the slot receipts about these contents collected; reads only; a gate of `make closure-verify`; exit 0 or 2
	@uv run python results/ci/final_head_tests.py gate

final-head-tests:  ## D168: read the pinned hosted run of the last pushed commit of FINAL_HEAD_WAVE once and, when it did not end green, store it as red with its receipts under results/ci/final_head_tests/<wave>/; all or nothing: refuses a run of another commit, a moved branch, a run that has not ended, receipts of another commit, and a green run (needs GITHUB_TOKEN; exit 3 without one, 2 when refused)
	@uv run python results/ci/final_head_tests.py fetch --wave $(FINAL_HEAD_WAVE)

final-head-tests-dry-run:  ## D168: every request and every rule of final-head-tests for FINAL_HEAD_WAVE, printing what would be stored; writes nothing (needs GITHUB_TOKEN)
	@uv run python results/ci/final_head_tests.py fetch --wave $(FINAL_HEAD_WAVE) --dry-run

final-head-tests-check:  ## D168: every archived wave from wave 8 on has its pushed head either green and stored by D145 with receipts of that commit itself, or red, stored and named in a decision entry, never both and never neither; a red pin that is not stored is pending while its wave is open (STRICT=1: fails); from the stored files and git, no network. Also the second command of ci-final-head-check, so a step of the extended and full tiers
	@uv run python results/ci/final_head_tests.py check $(if $(STRICT),--require-stored,)

final-head-export:  ## D192: the rows of <git dir>/final-head-tests/ about COMMIT (default HEAD) and the cases of the JUnit report beside them as one file outside the tree, <git dir>/final-head-export/ or OUT=<file>; the same files give the same bytes; refuses rows cut short or of another commit; writes no row and nothing in the tree
	@uv run python results/ci/final_head_export.py export $(if $(COMMIT),--commit $(COMMIT),) $(if $(OUT),--out $(OUT),) $(if $(SAID_BY),--said-by "$(SAID_BY)",)

final-head-export-verify:  ## D192: BUNDLE=<file>; what a third party runs in a clone that holds the commit: rows, commit, tree, contents hash, verdicts, case counts and the receipts about the same contents are recomputed from the file and git (COLLECTED=<output of pytest --collect-only -q -o addopts=>: the case ids are the ids collected); writes nothing and opens no gate; does not show that the run took place; exit 0 consistent and green, 1 consistent and red, 2 not consistent, 3 the commit is not in the clone
	@uv run python results/ci/final_head_export.py verify $(BUNDLE) $(if $(COLLECTED),--collected $(COLLECTED),)

final-head-export-store:  ## D192: BUNDLE=<file>; copy a consistent bundle to results/ci/final_head_local/<commit>/<16 hex of its SHA-256>.json; only rows of HEAD or of an ancestor, once, never replaced; the commit that adds the file is a new head and the file says nothing about it
	@uv run python results/ci/final_head_export.py store $(BUNDLE)

final-head-local-check:  ## D192: every stored bundle is the bytes its name hashes, is consistent with its commit, was added by a strict descendant of that commit and was never modified or removed by a later commit; says whether the bundles of one commit hold the same case list; from the tree and git, no network
	@uv run python results/ci/final_head_export.py check

final-head-export-rehearsal:  ## D192: read every stored bundle in a scratch clone at its commit with one changed copy per rule, then store, commit and check there with one step per rule of the store; write results/ci/final_head_local/REHEARSAL.json (COLLECTED=<file>: also the hash of the ids collected; without it the committed block is carried); runs no test
	@uv run python results/ci/final_head_export.py rehearse --write $(if $(COLLECTED),--collected $(COLLECTED),)

final-head-export-rehearsal-check:  ## D192: the same rehearsal, writing nothing in the tree; fails unless the committed record is what it gives
	@uv run python results/ci/final_head_export.py rehearse --check

final-head-export-tracking:  ## D238: write the exact-final-head local-row export/transport tracking record from the append-only bundle store and pinned transport observations; no network, no row, no ref
	@uv run python results/ci/final_head_export_tracking.py write

final-head-export-tracking-check:  ## D238: the committed tracking record is current and its open local-row state is shown, not hidden (REQUIRE_LOCAL=1 also refuses while no tracked local row exists); no network
	@uv run python results/ci/final_head_export_tracking.py check $(if $(REQUIRE_LOCAL),--require-local,)

.PHONY: slot-handover-plan slot-handover-rehearsal slot-handover-rehearsal-check final-head-carry-out final-head-carry-in final-head-transport-observe final-head-transport-pin final-head-transport-check final-head-transport-scope final-head-transport-scope-check

slot-handover-plan:  ## D203: what the archive of the open wave and the storing of the rows about its pushed head need, in the order they are committed, and which steps hold in the tree read; prints the table entry from git and the bundles that were named and are held by no file; writes nothing and is committed nowhere
	@uv run python results/ci/slot_handover.py plan $(if $(HANDOVER_WAVE),--wave $(HANDOVER_WAVE),)

slot-handover-rehearsal:  ## D203: walk the archive of the open wave in scratch clones at its pushed head, with each wrong order, and carry every bundle stored for that head from a clone that is then removed to one that never held it; write results/ci/slot_handover/; archives nothing in the tree, runs no test, pushes nothing
	@uv run python results/ci/slot_handover.py rehearse --write $(if $(HANDOVER_WAVE),--wave $(HANDOVER_WAVE),)

slot-handover-rehearsal-check:  ## D203: the same rehearsal, writing nothing in the tree; fails unless the committed record is what it gives; in no aggregate gate
	@uv run python results/ci/slot_handover.py rehearse --check $(if $(HANDOVER_WAVE),--wave $(HANDOVER_WAVE),)

final-head-carry-out:  ## D203: BUNDLE=<file>; a consistent bundle as a blob under refs/malha/final-head-local/<commit>/<16 hex> of this clone, so it can be pushed without a commit and without moving a branch; refuses a ref that holds other bytes; writes nothing in the tree
	@uv run python results/ci/slot_handover.py carry-out $(BUNDLE)

final-head-carry-in:  ## D203: read every ref under refs/malha/final-head-local/ of this clone by the rules of final-head-export-verify and refuse one whose blob is not its name; FETCH=1 first fetches the refs from origin without moving a branch, STORE=1 also stores each consistent bundle as final-head-export-store does; writes no row and opens no gate
	@uv run python results/ci/slot_handover.py carry-in $(if $(FETCH),--fetch,) $(if $(STORE),--store,)

final-head-transport-observe:  ## D227: observe the mutable final-head transport refs of REMOTE (default origin), bind each advertised ref to its immutable object id and bundle hash, keep malformed or red rows as rows, and write one observation outside the tree or to OUT=<file>; no branch or transport ref of this clone moves
	@uv run python results/ci/final_head_transport.py observe --remote $(if $(REMOTE),$(REMOTE),origin) $(if $(OUT),--out $(OUT),)

final-head-transport-pin:  ## D227: OBSERVATION=<file>; pin a transport observation, green or red, under results/ci/final_head_transport/observations/<16 hex of its SHA-256>.json and regenerate the owned closure-scope rendering in the same write cascade; pins are never replaced
	@uv run python results/ci/final_head_transport.py pin $(OBSERVATION)

final-head-transport-check:  ## D227: recompute every pinned transport observation from git and the tracked bundle store, hold the pin directory append-only, require the closure-scope rendering current, and detect refs moved or no longer advertised across pins; REMOTE=<name> also compares a live advertisement; no network without REMOTE
	@uv run python results/ci/final_head_transport.py check $(if $(REMOTE),--remote $(REMOTE),)

final-head-transport-scope:  ## D227: regenerate results/ci/final_head_transport/CLOSURE_SCOPE.md from the pinned observations and the fixed-point boundary this layer does not cross
	@uv run python results/ci/final_head_transport.py scope --write

final-head-transport-scope-check:  ## D227: fail unless the closure-scope rendering is what the pinned observations render to
	@uv run python results/ci/final_head_transport.py scope --check

ci-final-head-dry-run:  ## D157: every request and every rule of ci-final-head for FINAL_HEAD_WAVE, printing what would be stored; writes nothing and replaces nothing (needs GITHUB_TOKEN; exit 3 without one, 2 when refused)
	@uv run python results/ci/final_head_evidence.py fetch --wave $(FINAL_HEAD_WAVE) --dry-run

RUN_ATTEMPTS_WAVE ?= w13
run-attempts:  ## D204: read every attempt of the pinned hosted run of RUN_ATTEMPTS_WAVE once (the run, each attempt, its jobs with steps and annotations, the artifacts and their receipts) and store it under results/ci/run_attempts/<wave>/; all or nothing, never replaced: refuses an attempt left out, of another commit or not completed, an artifact no single job uploaded, and a green run with a tier that has no receipt from a job that succeeded (needs GITHUB_TOKEN; exit 3 without one, 2 when refused)
	@uv run python results/ci/run_attempts.py fetch --wave $(RUN_ATTEMPTS_WAVE)

run-attempts-dry-run:  ## D204: every request and every rule of run-attempts for RUN_ATTEMPTS_WAVE; writes nothing (needs GITHUB_TOKEN)
	@uv run python results/ci/run_attempts.py fetch --wave $(RUN_ATTEMPTS_WAVE) --dry-run

run-attempts-check:  ## D204: every stored attempt record is what its observation and receipts render to: attempts 1..N all present, an attempt that did not conclude success counts as no validation run, a job an attempt lists and did not run is named as carried, an artifact of a job that did not succeed is never counted; a run D145 or D168 stored at a later attempt has a record here and D145 took the counted artifacts; from the stored files and git, no network; never about HEAD
	@uv run python results/ci/run_attempts.py check

skip-reconcile:  ## D127: write results/ci/SKIP_RECONCILIATION.{json,md}: every skip of every archived receipt under its declared cause, and why receipts of one content hash skip different tests; about the archive, never HEAD
	uv run python scripts/skip_reconciliation.py

skip-reconcile-check:  ## D127: fail on a skip site under tests/ without a declared cause, a receipt skip no site explains, a skip difference the content decides, or a stale rendering (also in the test suite)
	@uv run python scripts/skip_reconciliation.py --check

RECEIPTS ?= results/ci/validation_receipt.json results/ci/github_actions_receipt.json results/ci/github_actions_full_receipt.json
skip-explain:  ## D127: RECEIPTS="a.json b.json": print each skip with its cause and reconcile the receipts against each other and against git; writes nothing
	@uv run python scripts/skip_reconciliation.py explain $(RECEIPTS)

SKIP_PROFILE_PYTHON ?=
SKIP_PROFILE_WORKDIR ?=
skip-profile-replay:  ## D158: COMMIT=sha: build the three kinds of clone of that commit (commit+base+tags, hosted checkout, plain clone) from this repository's objects, probe each object store and run only the tests reached by a skip site of the replayed cause (closure_object_not_fetched); writes results/ci/skip_profile/replay_<sha>.json and README.md. Not a validation run
	uv run python scripts/skip_profile.py replay --commit $(COMMIT) $(if $(SKIP_PROFILE_PYTHON),--python $(SKIP_PROFILE_PYTHON)) $(if $(SKIP_PROFILE_WORKDIR),--workdir $(SKIP_PROFILE_WORKDIR))

skip-profile-check:  ## D158: fail on a declared skip site that reaches no test, a recorded skip of a test its site does not reach, a replay whose skips are not the predicted ones or not those of the receipts run on its commit, or a stale rendering; runs no test and builds no clone (also in the test suite)
	@uv run python scripts/skip_profile.py --check

skip-profile-reach:  ## D158: print every declared skip site with the tests it can stop; writes nothing
	@uv run python scripts/skip_profile.py reach

skip-profile-render:  ## D158: re-render results/ci/skip_profile/README.md from the records and the archived receipts; the top-level slot is not listed (D166)
	@uv run python scripts/skip_profile.py render

slot-tier:  ## D167: run the tests that can read results/ci/ on this head (the ones whose result the receipts of an earlier commit do not cover once the slot is replaced); exits with pytest's code, writes nothing in the tree; a gate of closure-verify. Not a validation run
	uv run python scripts/slot_guard.py tier $(SLOT_TIER_FILES)

slot-guard-check:  ## D167: fail when the tier is not a gate of closure-verify, a gate an experiment found slot-dependent is reached by no test of the tier, a probed test file opened results/ci/ outside the tier, or the rendering is stale; runs no test, builds no clone, reads neither HEAD nor the slot (also in the test suite)
	@uv run python scripts/slot_guard.py --check

slot-guard-reach:  ## D167: print every test file that can read results/ci/ with the chain of names that puts it in the tier; writes nothing
	@uv run python scripts/slot_guard.py reach

evidence-atomicity-gate:  ## D178: HEAD of the open wave, read from its git objects: each receipt names the head or an ancestor, states the hash of the commit it names, and every commit after that commit has one parent and changes only the closing writes of the wave (slot, closing record, outcome, ledger, step-5 record); the pieces name each other by bytes; a gate of `make closure-verify`; reads only; exit 0 or 2
	@uv run python results/ci/evidence_atomicity.py gate $(if $(CLOSURE_WAVE),--wave $(CLOSURE_WAVE),)

evidence-atomicity-check:  ## D178: results/ci/evidence_atomicity/ is what git gives for the archived closed waves at their integrated heads, and the dependency graph of the evidence has no cycle, follows the order and names holders that exist; no network, does not depend on the slot
	@uv run python results/ci/evidence_atomicity.py --check

evidence-atomicity-write:  ## D178: write results/ci/evidence_atomicity/ATOMICITY.json and README.md again from git objects (after a wave is archived)
	@uv run python results/ci/evidence_atomicity.py write

evidence-atomicity-graph:  ## D178: print which piece of closing evidence depends on which, and the rule or function that holds each dependency; writes nothing
	@uv run python results/ci/evidence_atomicity.py graph

final-head-tier-plan:  ## D175: the commit the slot receipts ran at, the paths under results/ci/ changed since, and the test files that can read results/ci/ (selected by text); runs nothing; exit 2 if a path outside results/ci/ differs (then the whole suite is owed)
	@uv run python scripts/final_head_tier.py plan

final-head-tier:  ## D175: run only those test files, in one process, at the head the closing order produced; writes nothing, is no receipt, and says nothing about the tests it did not select
	uv run python scripts/final_head_tier.py run

FROZEN_BASE ?=
FRESH_WORKDIR ?=
fresh-receipt:  ## one command: clone HEAD with history into an empty directory, bootstrap, run CI_TIER there once; writes results/ci/validation_receipt.json and results/ci/fresh_clone_run.json
	uv run python scripts/fresh_clone_receipt.py run --tier $(CI_TIER) $(if $(FROZEN_BASE),--frozen-base $(FROZEN_BASE),) --install $(if $(FRESH_WORKDIR),--workdir $(FRESH_WORKDIR),)

fresh-receipt-check:  ## the committed local receipt is the file one fresh-clone run wrote (bytes, commit, one invocation)
	@uv run python scripts/fresh_clone_receipt.py check

CI_BRANCH ?= $(shell git rev-parse --abbrev-ref HEAD)
ci-observe:  ## D080: record which GitHub Actions runs exist for CI_BRANCH (needs GITHUB_TOKEN; without one, records that nothing was observed)
	@uv run python scripts/ci_validate.py observe --branch $(CI_BRANCH)

ci-fetch:  ## record the Actions runs at the remote head of CI_BRANCH and transactionally store each job's uploaded receipt only when one successful run at the exact local HEAD supplies both exact artifacts with matching zip digests; stale/moved slot bytes may be replaced, current red evidence is never overwritten (needs GITHUB_TOKEN)
	@uv run python scripts/ci_validate.py observe --branch $(CI_BRANCH) --fetch-receipt --exact-closure --require-green

fp-readiness:  ## D082: is every sampled false positive's evidence complete; with POOL=<scratch> also compare scan images
	uv run python scripts/fp_review.py readiness --check $(if $(POOL),--pool $(POOL),)
	uv run python scripts/build_v22_fp_rehearsal.py --check

fp-live-receipt:  ## D092: POOL=<scratch> [PACKET=<dir>]: verify every world and scan image of the sample and practice set, write instrument/LIVE_IMAGE_CHECK.*
	uv run python scripts/fp_review.py readiness --pool $(POOL) --receipt $(if $(PACKET),--packet $(PACKET),)

fp-blinding:  ## D092: how well origin and arm can be guessed from the blind sheet's columns (reads the key; prints accuracies only)
	uv run python scripts/fp_blinding_audit.py --check

fp-blind-view:  ## D102: the claim text a reviewer is shown has no pipeline label left; the committed view is current
	uv run python scripts/fp_blind_view.py --check

fp-blind-view-audit:  ## D102: what the view removes and what a program still guesses from it (reads the key; prints counts and accuracies only)
	uv run python scripts/fp_blind_view_audit.py --check

fp-blind-packet:  ## D102: POOL=<scratch> OUT=<dir>: write the reading packet in the blind view and check it
	uv run python scripts/fp_blind_view.py packet --pool $(POOL) --out $(OUT)

fp-protocol:  ## D116: write the issued pin, protocol manifest, handouts and the dry-run record
	uv run python scripts/fp_protocol.py
	uv run python scripts/fp_protocol.py dry-run

fp-protocol-check:  ## D116: issued files as pinned, protocol files current, review state consistent (no dry run)
	uv run python scripts/fp_protocol.py --check
	uv run python scripts/fp_protocol.py verify

fp-dry-run:  ## D116: every step of the review on placeholder codes in a temporary directory; fails unless the record is current
	uv run python scripts/fp_protocol.py dry-run --check

fp-role-packet:  ## D116: ROLE=first|second POOL=<scratch> OUT=<new dir>: write one rater's packet and verify it
	uv run python scripts/fp_protocol.py packet --role $(ROLE) --pool $(POOL) --out $(OUT)

fp-close:  ## D116, D208: A=<id> [B=<id2>]: the closure of D116 behind the refusals of D208 (a sheet out and not withdrawn, a late file not taken back, the owner's policy); DRY=1 writes nothing
	uv run python scripts/fp_adjudication_guard.py close --a $(A) $(if $(B),--b $(B),) $(if $(DRY),--dry-run,)

fp-close-audit:  ## D208: A=<id> [B=<id2>]: which of the four gaps of D196 a review, open or closed, is in; exit 1 when one is; writes nothing
	uv run python scripts/fp_adjudication_guard.py audit --a $(A) $(if $(B),--b $(B),)

fp-machine-dry-run:  ## D137: six patterns of placeholder codes, the trail, the opened files and their controls; writes machine_dry_run/
	uv run python scripts/fp_machine_dry_run.py

fp-machine-dry-run-check:  ## D137: the same run; fails unless the committed files are what it produces and the record says ok
	uv run python scripts/fp_machine_dry_run.py --check

fp-machine-dry-run-verify:  ## D137: offline, seconds: the record's verdict recomputed, the trail against the protocol, pin and recorded head
	uv run python scripts/fp_machine_dry_run.py verify

fp-packet-receipt:  ## D137, D144: POOL=<scratch> [OUT=<new dir>]: regenerate the worlds, build and damage both rater packets, write PACKET_RECEIPT.* (needs the pinned Tesseract); OUT keeps the packets
	uv run python scripts/fp_machine_dry_run.py packets --pool $(POOL) $(if $(OUT),--out $(OUT),)

fp-packet-completion:  ## D144: write the answer-sheet schema, the offline checks of order and redaction, and their page
	uv run python scripts/fp_packet_completion.py

fp-packet-completion-check:  ## D144: the same; fails unless the committed files are what it produces
	uv run python scripts/fp_packet_completion.py --check

fp-packet-completion-verify:  ## D144: offline, seconds: the files current and the live record of the packets valid
	uv run python scripts/fp_packet_completion.py verify

fp-packet-completion-live:  ## D144: PACKETS=<dir with first/ and second/>: every scan image and text file, one archive per packet, the damage controls; writes LIVE_PACKET_CHECKS.*
	uv run python scripts/fp_packet_completion.py live --packets $(PACKETS)

fp-execution:  ## D163: write the owner's packet, the decision template, the analysis plan and the dry run of the return, the trail and the readings
	uv run python scripts/fp_execution.py

fp-execution-check:  ## D163: the same run; fails unless the committed files are what it produces and every control is detected
	uv run python scripts/fp_execution.py --check

fp-execution-preflight:  ## D163: go / no-go for handing a person a packet: exit 0 go, 2 no_go (the owner has not decided), 1 a committed record is wrong; writes nothing
	uv run python scripts/fp_execution.py preflight

fp-adjudication-design:  ## D172: write the design reading of the audit sample, the dry run of the blind adjudication and of the return reading, the owner's runbook and packet script
	uv run python scripts/fp_adjudication_design.py

fp-adjudication-design-check:  ## D172: the same run; fails unless the committed files are what it produces and every control holds
	uv run python scripts/fp_adjudication_design.py --check

fp-adjudication-design-verify:  ## D172: offline, seconds: the record's verdict, the design reading recomputed from the committed sample, the pages
	uv run python scripts/fp_adjudication_design.py verify

fp-owner-next:  ## D172: the stage of the hand review from the files, who it waits on, the commands: exit 0 the coordinator can act, 2 it waits on a person, 1 a record is wrong; writes nothing
	uv run python scripts/fp_adjudication_design.py owner-next

fp-adjudication-rehearsal:  ## D181: write the rehearsal of the blind adjudication forward and back on placeholder codes, the separation limits and the commands file
	uv run python scripts/fp_adjudication_rehearsal.py

fp-adjudication-rehearsal-check:  ## D181: the same run; fails unless the committed files are what it produces and every row holds
	uv run python scripts/fp_adjudication_rehearsal.py --check

fp-adjudication-rehearsal-verify:  ## D181: offline, seconds: the record's rows, the limits recomputed from the committed sample, the pages
	uv run python scripts/fp_adjudication_rehearsal.py verify

fp-adjudication-rehearsal-commands:  ## D181: the walk as commands on a scratch directory with placeholder codes; writes nothing in the repository
	bash results/v22/fp_audit/adjudication_rehearsal/OWNER_REHEARSAL.sh

fp-adjudication-absence:  ## D196: write the rehearsal of the absent and the abstaining adjudicator, the ledger of receipts, what unresolved items leave open, the owner's packet and the commands file
	uv run python scripts/fp_adjudication_absence.py

fp-adjudication-absence-check:  ## D196: the same run; fails unless the committed files are what it produces and every row holds
	uv run python scripts/fp_adjudication_absence.py --check

fp-adjudication-absence-verify:  ## D196: offline, seconds: the record's rows, the consequences recomputed from the committed sample and held to D181 where nothing is unresolved, the pages
	uv run python scripts/fp_adjudication_absence.py verify

fp-adjudication-absence-commands:  ## D196: the walk as commands on a scratch directory with placeholder codes; writes nothing in the repository
	bash results/v22/fp_audit/adjudication_absence/OWNER_ABSENCE.sh

fp-adjudication-guard:  ## D208: write the rehearsal of the guarded closure and import, the take-back and the audit against the four gaps of D196, and the commands file
	uv run python scripts/fp_adjudication_guard.py

fp-adjudication-guard-check:  ## D208: the same run; fails unless the committed files are what it produces and every row holds
	uv run python scripts/fp_adjudication_guard.py --check

fp-adjudication-guard-verify:  ## D208: offline, seconds: the record's rows, every finding of D196 answered by a row, the pages
	uv run python scripts/fp_adjudication_guard.py verify

fp-adjudication-guard-commands:  ## D208: the walk as commands on a scratch directory with placeholder codes; writes nothing in the repository
	bash results/v22_fp_adjudication_guard/OWNER_GUARD.sh

fp-adjudication-human-package:  ## D219: write the exact operator packet, the missing-data audit and the synthetic import/reveal/rollback rehearsals
	uv run python scripts/fp_adjudication_human_package.py

fp-adjudication-human-package-check:  ## D219: the same run; fails unless the committed files are what it produces and every rehearsal row holds
	uv run python scripts/fp_adjudication_human_package.py --check

fp-adjudication-human-package-verify:  ## D219: offline, seconds: committed artifacts coherent, guarded commands present, no unguarded real-use command
	uv run python scripts/fp_adjudication_human_package.py verify

fp-adjudication-human-package-audit:  ## D219: read-only audit of which decision, rater, reconciliation and adjudication files are absent now
	uv run python scripts/fp_adjudication_human_package.py audit-current

fp-adjudication-execution-automation:  ## D228: write the execution-automation artifacts and refresh the state-dependent D219 audit renderings
	uv run python scripts/fp_adjudication_execution_automation.py

fp-adjudication-execution-automation-check:  ## D228: the same run; fails unless the committed files are what it produces and every drill holds
	uv run python scripts/fp_adjudication_execution_automation.py --check

fp-adjudication-execution-automation-verify:  ## D228: offline, seconds: committed artifacts current, rollback/CSV drill records coherent, no unguarded real-use command
	uv run python scripts/fp_adjudication_execution_automation.py verify

fp-adjudication-execution-refresh-audit:  ## D228: regenerate only the state-dependent missing-data audit, precondition and operator-next artifacts; DRY=1 prints what would change
	uv run python scripts/fp_adjudication_execution_automation.py refresh-audit $(if $(DRY),--dry-run,)

fp-adjudication-execution-owner-preconditions:  ## D228: machine-readable owner-decision and machine-record preconditions: exit 0 go, 2 no-go, 1 a record is wrong; writes nothing
	uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions

fp-adjudication-execution-operator-next:  ## D228: the exact current operator next step with guarded adjudication commands: exit 0 coordinator can act, 2 waits on a person, 1 a record is wrong; writes nothing
	uv run python scripts/fp_adjudication_execution_automation.py operator-next

fp-adjudication-execution-validate-csv:  ## D228: SHEET=<issued csv> FILLED=<returned csv>: validate a returned adjudication CSV and print the operator disposition; writes nothing
	uv run python scripts/fp_adjudication_execution_automation.py validate-csv --sheet "$(SHEET)" --filled "$(FILLED)"

fp-adjudication-execution-drills:  ## D228: rerun the rollback drill matrix on temporary placeholder codes and print it; writes nothing in the repository
	uv run python scripts/fp_adjudication_execution_automation.py drills

fp-adjudication-owner-cascade:  ## D240: write the dependency cascade, cross-artifact controls, rollback drills and exact operator agenda
	uv run python scripts/fp_adjudication_owner_cascade.py

fp-adjudication-owner-cascade-check:  ## D240: the same run; fails unless the committed files are what it produces and every drill/control holds
	uv run python scripts/fp_adjudication_owner_cascade.py --check

fp-adjudication-owner-cascade-verify:  ## D240: read-only, seconds: committed cascade artifacts are current and coherent; no scratch walk
	uv run python scripts/fp_adjudication_owner_cascade.py verify

fp-adjudication-owner-cascade-refresh:  ## D240: regenerate only state-dependent readiness artifacts after owner/rater/adjudicator files appear; DRY=1 prints what would change
	uv run python scripts/fp_adjudication_owner_cascade.py refresh $(if $(DRY),--dry-run,)

fp-adjudication-owner-cascade-agenda:  ## D240: print the exact operator agenda: exit 0 coordinator can act, 2 waits on a person, 1 a record is wrong; writes nothing
	uv run python scripts/fp_adjudication_owner_cascade.py agenda

fp-adjudication-owner-cascade-drills:  ## D240: rerun the artifact-appearance and rollback cascade drills on temporary placeholder files; writes nothing in the repository
	uv run python scripts/fp_adjudication_owner_cascade.py drills

fp-adjudication-execution-packet:  ## D276: write the execution-infrastructure controls and adjudication consequence map
	uv run python scripts/fp_adjudication_execution_packet.py

fp-adjudication-execution-packet-check:  ## D276: the same controls; fails unless the committed files are what the script writes
	uv run python scripts/fp_adjudication_execution_packet.py --check

fp-adjudication-execution-packet-verify:  ## D276: read-only, seconds: committed execution infrastructure artifacts current and controls hold
	uv run python scripts/fp_adjudication_execution_packet.py verify

fp-adjudication-packet:  ## D276: SHEET=<issued csv> SOURCE_PACKET=<verified first packet> OUT=<new dir>: write a blind adjudicator packet
	uv run python scripts/fp_adjudication_execution_packet.py packet --sheet "$(SHEET)" --source-packet "$(SOURCE_PACKET)" --out "$(OUT)"

fp-adjudication-packet-verify:  ## D276: PACKET=<dir>: verify a local blind adjudicator packet; writes nothing
	uv run python scripts/fp_adjudication_execution_packet.py packet-verify --packet "$(PACKET)"

fp-adjudication-blind-workflow:  ## D309: write the executable blinded-labeling workflow, import contract, lock contract, cascade preview, owner packet and scratch rehearsal
	uv run python scripts/fp_adjudication_blind_workflow.py

fp-adjudication-blind-workflow-check:  ## D309: the same run; fails unless committed files are what it produces and every rehearsal row holds
	uv run python scripts/fp_adjudication_blind_workflow.py --check

fp-adjudication-blind-workflow-verify:  ## D309: read-only, seconds: committed workflow artifacts current, scratch interface rows coherent, no item id or fixture value copied
	uv run python scripts/fp_adjudication_blind_workflow.py verify

fp-adjudication-blind-workflow-validate-rater-archive:  ## D309: ARCHIVE=<tar> ROLE=<first|second> AUDITOR=<id> [SHA256=<hex>]: non-writing rater-return validation
	uv run python scripts/fp_adjudication_blind_workflow.py validate-rater-archive --archive "$(ARCHIVE)" --role "$(ROLE)" --auditor "$(AUDITOR)" $(if $(SHA256),--sha256 "$(SHA256)",)

fp-adjudication-blind-workflow-validate-adjudication-csv:  ## D309: SHEET=<issued csv> FILLED=<returned csv>: non-writing adjudication CSV validation
	uv run python scripts/fp_adjudication_blind_workflow.py validate-adjudication-csv --sheet "$(SHEET)" --filled "$(FILLED)"

fp-adjudication-blind-workflow-cascade-preview:  ## D309: read-only current consequence cascade preview; writes nothing
	uv run python scripts/fp_adjudication_blind_workflow.py cascade-preview

fp-adjudication-blind-workflow-owner-packet:  ## D309: PACKET_OUT=<new dir>: write a local owner packet copy; makes no decision and writes no review file
	uv run python scripts/fp_adjudication_blind_workflow.py owner-packet --out "$(PACKET_OUT)"

fp-adjudication-humanpacket-ops:  ## D323: write hash-only packet custody/access controls, cascade controls, scratch rehearsal and human-packet runbook
	uv run python scripts/fp_adjudication_humanpacket_ops.py

fp-adjudication-humanpacket-ops-check:  ## D323: the same controls; fails unless committed files are what the script writes
	uv run python scripts/fp_adjudication_humanpacket_ops.py --check

fp-adjudication-humanpacket-ops-verify:  ## D323: read-only, seconds: committed human-packet controls current, scratch negative controls hold, no item id or fixture alias copied
	uv run python scripts/fp_adjudication_humanpacket_ops.py verify

fp-adjudication-humanpacket-custody-event:  ## D323: EVENT=<json>: validate one hash-only packet custody event object or chain array; writes nothing
	uv run python scripts/fp_adjudication_humanpacket_ops.py validate-custody-event --event "$(EVENT)"

fp-adjudication-humanpacket-scan-packet:  ## D323: ROLE=<first|second|adjudicator> ROOT=<dir>: non-writing path-boundary preflight of a handoff tree
	uv run python scripts/fp_adjudication_humanpacket_ops.py scan-packet-tree --role "$(ROLE)" --root "$(ROOT)"

fp-adjudication-humanpacket-export:  ## D323: PACKET_OUT=<new dir>: write a local operations card export; makes no decision and writes no review file
	uv run python scripts/fp_adjudication_humanpacket_ops.py export-packet --out "$(PACKET_OUT)"

owner-decision-dossier:  ## D241/D244/D262/D275: write the consolidated owner-decision execution dossier across prereg-v3, Hugging Face, arXiv, human FP adjudication, revenue field, seed-521 and the guarded close, plus the scratch fixed-point rehearsal and operator external-evidence packet; makes no decision
	uv run python scripts/owner_decision_execution_dossier.py
	uv run python scripts/owner_operator_evidence_packet.py

owner-decision-dossier-check:  ## D241/D244/D262/D275: regenerate in memory and byte-check the dossier, rendering, fixed-point rehearsal and operator external-evidence packet; verify stable pins, volatile refresh boundaries, adversarial transcription refusals, consequences, rollback, commands, evidence slots, human attestations, open states and no owner decision
	uv run python scripts/owner_decision_execution_dossier.py --check
	uv run python scripts/owner_operator_evidence_packet.py --check

owner-fp-hf-endgame:  ## D335: write the cross-cascade owner/FP/HF external-decision endgame binder; makes no decision, label, attestation, capture, upload or publication
	uv run python scripts/owner_fp_hf_endgame.py

owner-fp-hf-endgame-check:  ## D335: regenerate in memory and byte-check the endgame binder; verify open states, upstream pins, boundaries and negative controls
	uv run python scripts/owner_fp_hf_endgame.py --check

owner-fp-execution-barrier:  ## D344: write the executable hash-only owner/FP admission, blind-transition and cascade barrier harness; makes no decision, label, attestation, capture or authorization
	uv run python scripts/owner_fp_execution_barrier_harness.py

owner-fp-execution-barrier-check:  ## D344: regenerate in memory and byte-check the barrier harness; verify phase gates, transition refusals, cascade shapes, upstream pins and negative controls
	uv run python scripts/owner_fp_execution_barrier_harness.py --check

owner-fp-endgame-orchestration:  ## D357: write the owner/FP endgame orchestration over owner-option, blind-route, cascade and operator-card controls; makes no decision, label, attestation, capture or authorization
	uv run python scripts/owner_fp_endgame_orchestration.py

owner-fp-endgame-orchestration-check:  ## D357: regenerate in memory and byte-check the endgame orchestration; verify exhaustive synthetic matrices, routes, cascade shapes, operator-card boundaries, upstream pins and negative controls
	uv run python scripts/owner_fp_endgame_orchestration.py --check

d369-follower-fixedpoint:  ## D378: regenerate the generated followers of the D369 packet to a fixed point in the order derived from their own pin records (no hand order), prove it by an idempotent rebuild and write results/d369_follower_fixedpoint/FIXEDPOINT.json; only owning programs write; refused while the HF builder cascade is stale; not validation
	uv run python scripts/d369_follower_fixedpoint.py run

d369-follower-fixedpoint-plan:  ## D378: read only: the derived edges and order, the stale stages and the upstream guard; exit 0 nothing stale, 1 stale, 2 no trusted order or a guard not holding
	@uv run python scripts/d369_follower_fixedpoint.py plan

d369-follower-fixedpoint-check:  ## D378: read only: the committed record is a reached fixed point for the order derived now, every stage check and the upstream guard exit 0, every inter-stage pin is current and explained by a derived edge
	@uv run python scripts/d369_follower_fixedpoint.py check

fp-status:   ## D082: progress of the hand audit per filed sheet (counts only, no code)
	uv run python scripts/fp_review.py status
