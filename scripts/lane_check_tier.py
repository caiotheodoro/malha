"""Where the check targets added since the wave-12 head run, and a run of them (post hoc).

The wave-13 verifier report, not blocking 7: the check targets of five lanes were in no
aggregate gate, and one of them was stale at the closed head with nothing to say so (not
blocking 1). This script holds a table of every make target added after BASE and two
tiers that run the ones that can be run without closing on themselves.

A check can sit in one of two places, and which one is measured, not chosen:

  RECEIPT  a step of the `extended` tier of scripts/ci_validate.py (`make lane-check-tier`),
           so every receipt, local and hosted, names it. A receipt is about the tracked
           tree without results/ci/ (D080), and the closing order ends with commits that
           change only that directory. A member therefore opens no file under results/ci/:
           the probe below lists what each program opened.
  CLOSED   a gate of `make closure-verify` (`make lane-check-tier-closed`), run at the head
           the closing order produced. A member may read results/ci/. It may not hold a
           committed record that the closing writes move, because the repair is then a
           commit the order has to be walked again for, and the walk writes again: the
           experiment below runs each program at the commit the receipts of a closed wave
           name and at that wave's closed head, and a member holds at both.

A check that fits neither is `worker_only` with its reason, and `wanted` names the tier it
would join. `--check` refuses to leave it outside once its probe says it fits.

    uv run python scripts/lane_check_tier.py plan                 # the table, printed
    uv run python scripts/lane_check_tier.py run --tier receipt   # make lane-check-tier
    uv run python scripts/lane_check_tier.py run --tier closed    # make lane-check-tier-closed
    uv run python scripts/lane_check_tier.py probe --write        # what each program opens under results/ci/
    uv run python scripts/lane_check_tier.py experiment --receipt-commit A --closed-head B --write [--merge]
    uv run python scripts/lane_check_tier.py controls             # negative controls, scratch files, no network
    uv run python scripts/lane_check_tier.py build                # base target list and the document
    uv run python scripts/lane_check_tier.py --check              # the static gate; runs no member

`run` executes the recipe lines of each member as the Makefile has them, in the order of
the table, never stops at a failure, and compares each exit code with the one the table
expects (a gate that is shut by design is expected shut). It refuses to run, exit 2, on a
table `--check` does not accept. It writes nothing.

What this does not see, and says so: a reader that is not a Python process (git, grep, a
shell); a program reached through a module it imports is probed with it, but the probe is
held to the blob of the entry program only; the experiment is about the two commits it
names and the programs as those commits had them. `suite` rows name a test that calls the
check on the committed tree; that the test and the target are the same check is read by a
person, the gate holds only that the test is there and, where the program opens
results/ci/, that its file is in the tier of D167. Nothing here is a validation run of a
head, and no receipt, test, frozen file or registered result is changed.
"""
from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D202"            # the lane's number; the integration may renumber
LANE = "aggregate-gate-new-targets"
BASE = "62cec51bc672fddd502334ccdcef64a147e90898"     # the wave-12 integrated head
OUT_DIR = "results/lane_check_tier"
BASE_TARGETS = f"{OUT_DIR}/TARGETS_AT_BASE.json"
PROBE = f"{OUT_DIR}/PROBE.json"
COVERAGE = f"{OUT_DIR}/COVERAGE.json"
COVERAGE_DECISION = "D233"
DOC = "docs/LANE_CHECK_TIER.md"
CI_DIR = "results/ci"
SCHEMA_PROBE = "malha-lane-check-tier-probe/1"
SCHEMA_EXPERIMENT = "malha-lane-check-tier-experiment/1"
SCHEMA_BASE = "malha-lane-check-tier-base-targets/1"
SCHEMA_COVERAGE = "malha-lane-check-aggregate-coverage/1"

RECEIPT, CLOSED, EXISTING, SUITE, WORKER = ("receipt_tier", "closed_head_tier", "existing_gate", "suite",
                                            "worker_only")
TIERS = {"receipt": RECEIPT, "closed": CLOSED}
TIER_TARGET = {RECEIPT: "lane-check-tier", CLOSED: "lane-check-tier-closed"}
CHECK, OWNER_GATE, BUILDER, TOOL = "check", "owner_gate", "builder", "tool"
# the step of scripts/ci_validate.py and the gate of results/ci/closure_runbook.py
STEP = ("lane_check_tier", ["make", TIER_TARGET[RECEIPT]], [])
GATE = ["make", TIER_TARGET[CLOSED]]
SUITE_GATES = (["make", "final-head-tests-gate"], ["make", "slot-tier"])
RUNBOOK = f"{CI_DIR}/closure_runbook.py"
CI_VALIDATE = "scripts/ci_validate.py"
OK, FAILED, REFUSED = 0, 1, 2
MEMBER_TIMEOUT = 1800


def row(target, decision, role, placement, why, *, expect=0, test=None, wanted=None):
    return {"target": target, "decision": decision, "role": role, "placement": placement, "why": why,
            "expect_exit": expect if role in (CHECK, OWNER_GATE) else None, "test": test, "wanted": wanted}


# Every make target added after BASE, in the order the tiers run. `why` is typed and is
# what a reader is asked to accept; the placement of a tier member is held to the records.
TABLE = [
    # D190: the slot changes hands
    row("slot-transition-gate", "D190", CHECK, EXISTING,
        "already a gate of closure-verify (closure_runbook.VERIFY, tests/test_slot_transition.py)"),
    row("slot-transition-check", "D190", CHECK, SUITE,
        "the suite runs the same committed-tree outputs check and byte comparison; it reads git objects "
        "and results/ci/slot_transition/, so it is not a receipt-tier step, and the test file is in the "
        "tier of D167",
        test="tests/test_slot_transition.py::test_the_record_is_the_rendering_and_earlier_waves_are_recorded_as_they_are"),
    # D192: local final-head rows as a file
    row("final-head-local-check", "D192", CHECK, SUITE,
        "the suite test invokes the same committed-store check and validates the committed rehearsal record; "
        "both read results/ci/final_head_local/, so the test file is in the tier of D167",
        test="tests/test_final_head_export.py::test_the_committed_store_holds_and_its_rehearsal_is_about_it"),
    row("final-head-export-rehearsal-check", "D192", CHECK, WORKER,
        "the byte-for-byte recomputation of results/ci/final_head_local/REHEARSAL.json in scratch clones "
        "(about a minute at the present store); the suite-covered committed-store/rehearsal check is the "
        "aggregate member"),
    row("final-head-export-rehearsal", "D192", BUILDER, WORKER, "writes the rehearsal record"),
    row("final-head-export", "D192", TOOL, WORKER,
        "reads rows in the git directory of the clone that ran the suite; a fresh clone holds none and is "
        "refused, which is not a failure of the tree"),
    row("final-head-export-verify", "D192", TOOL, WORKER, "needs BUNDLE=<file>; what a third party runs"),
    row("final-head-export-store", "D192", TOOL, WORKER, "needs BUNDLE=<file>; writes into the tree"),
    # D199: the audit of the wave-12 head
    row("w12-adversarial-audit-check", "D199", CHECK, CLOSED,
        "refuses a conflict marker line in results/ci/*.md and *.py, files the closing order writes after the "
        "receipts; its record is built from the audited head and from files outside results/ci/"),
    row("w12-adversarial-audit", "D199", BUILDER, WORKER, "writes the audit record"),
    # D193: the Tesseract of the pool check
    row("repro-pool-env-check", "D193", CHECK, RECEIPT,
        "the tracked local receipt reads as what it recorded; runs no Tesseract; seconds"),
    row("repro-pool-controls", "D193", CHECK, RECEIPT, "offline controls with fake binaries; seconds"),
    row("repro-pool-status", "D193", TOOL, WORKER,
        "prints the records about the pool check and judges nothing; reads the slot receipts; "
        "tests/test_repro_pool_env.py holds its labels"),
    row("repro-pool-probe", "D193", TOOL, WORKER,
        "its exit code is a property of the machine (the Tesseract on PATH), not of the tree: exit 3 where "
        "the distribution's build is installed, 0 where the pinned one is"),
    row("repro-pool-receipt", "D193", TOOL, WORKER,
        "regenerates pool worlds; needs the pinned Tesseract; `make repro-pool` is the step of the repro tier"),
    # D196: the absent adjudicator
    row("fp-adjudication-absence-verify", "D196", CHECK, RECEIPT,
        "offline, seconds: the record's rows and the consequences recomputed from the committed sample"),
    row("fp-adjudication-absence-check", "D196", CHECK, SUITE,
        "the same run inside the suite: the fixture builds every file and the test compares bytes; the "
        "target would repeat that run in the tier",
        test="tests/test_v22_fp_adjudication_absence.py::test_committed_files_are_what_the_script_writes"),
    row("fp-adjudication-absence", "D196", BUILDER, WORKER, "writes the rehearsal, ledger, packet and commands"),
    row("fp-adjudication-absence-commands", "D196", TOOL, WORKER,
        "a shell walk on a scratch directory with placeholder codes; "
        "tests/test_v22_fp_adjudication_absence.py holds the file to the list"),
    # D197: the revenue-field consequences
    row("revenue-field-no-adoption", "D197", CHECK, RECEIPT,
        "executes the decision in force (reads only): exit 0 while nothing of the D136 draft is adopted"),
    row("revenue-field-adoption-gate", "D197", OWNER_GATE, RECEIPT,
        "shut by design until the owner decides an adoption in a later entry: expected exit 2; an exit 0 "
        "with no such entry is a failure of this tier", expect=2),
    row("revenue-field-deepening-check", "D197", CHECK, CLOSED,
        "the only full recomputation of the D197 report (minutes). It cannot join the receipt tier because "
        "it deliberately reads prose under results/ci/ as a negative control while counting none of it; the "
        "wave-16 experiment saw the post-D205 program hold at the receipt commit and the closed head"),
    row("revenue-field-deepening", "D197", BUILDER, WORKER, "writes the report, the package and the document"),
    # D198: the priced blast radius
    row("seed521-blast-radius-check", "D198", CHECK, RECEIPT,
        "read-only, no world built: report, protocol and rendering agree and each named row is priced again"),
    row("seed521-blast-radius-build-check", "D198", CHECK, WORKER,
        "rebuilds two worlds and the registered analysis on scratch copies (minutes); the read-only check is "
        "the tier member; not among the lanes of the finding, left as it was"),
    row("seed521-blast-radius", "D198", BUILDER, WORKER, "writes the report and its document"),
    # ---- the targets of the other wave-14 lanes, added at the integration (D211) ----
    # D201: the pool sample in a container
    row("repro-pool-container-check", "D201", CHECK, RECEIPT,
        "the tracked container receipt reads as what it recorded; runs no docker and no Tesseract; seconds"),
    row("repro-pool-container-controls", "D201", CHECK, RECEIPT,
        "offline controls with fake docker programs; seconds"),
    row("repro-pool-container-plan", "D201", TOOL, WORKER, "prints the commands of the container route; judges nothing"),
    row("repro-pool-container-preflight", "D201", TOOL, WORKER,
        "its exit code is a property of the host (docker, a daemon, an image of HEAD), not of the tree"),
    row("repro-pool-container-build", "D201", TOOL, WORKER, "needs docker and the network; builds an image"),
    row("repro-pool-container-receipt", "D201", TOOL, WORKER,
        "needs the image of HEAD and a docker daemon; writes a receipt"),
    # D216: the exact-image/full-scope strengthening of the container route
    row("repro-pool-full-receipt", "D216", TOOL, WORKER,
        "regenerates every selected pool world on the host; needs the pinned Tesseract and minutes"),
    row("repro-pool-container-full-plan", "D216", TOOL, WORKER,
        "prints the full-pool container command as a dry-run; judges nothing, writes nothing"),
    row("repro-pool-container-full-receipt", "D216", TOOL, WORKER,
        "regenerates every selected pool world in the container; needs the exact image and minutes"),
    # D237: the machine-readable evidence matrix of the container route
    row("repro-pool-evidence-check", "D237", CHECK, RECEIPT,
        "recomputes the committed matrix from tracked receipts and git objects; runs no docker, "
        "no Tesseract and no world regeneration; seconds"),
    # D252: hosted/full-pool container-evidence readiness without execution
    row("repro-pool-container-readiness-check", "D252", CHECK, RECEIPT,
        "recomputes the wave-17-head readiness JSON and Markdown from tracked receipts, git objects "
        "and static workflow wiring; runs no docker, no Tesseract, no hosted API and no world regeneration; seconds"),
    row("repro-pool-container-readiness", "D252", BUILDER, WORKER,
        "writes the readiness JSON and Markdown"),
    # D266: the canonical scratch paper-PDF build
    row("paper-pdf", "D266", BUILDER, WORKER,
        "compiles the paper in scratch and atomically replaces both committed PDFs; it writes artifacts"),
    # D264: executable exact-head container/manual-hosted execution packets, still unexecuted
    row("repro-pool-execution-packet-check", "D264", CHECK, RECEIPT,
        "recomputes the exact wave-18-head sample/full execution packets, parses their shell files "
        "and holds them to prepared_not_executed; runs no docker, no GitHub API, no Tesseract and "
        "no world regeneration; seconds"),
    row("repro-pool-execution-packet", "D264", BUILDER, WORKER,
        "writes the execution packet JSON, Markdown and shell files"),
    # D273: one-command operator execution and binding, with only the sample executed
    row("repro-pool-operator-execution-check", "D273", CHECK, RECEIPT,
        "validates the committed exact wave-18-head local sample execution report, binding and "
        "receipt byte-for-byte relationships and scope boundaries; runs no docker, no GitHub API, "
        "no Tesseract and no world regeneration; seconds"),
    row("repro-pool-operator-execution-plan", "D273", TOOL, WORKER,
        "prints the one-command local and manual-hosted operator paths; judges nothing, writes nothing"),
    row("repro-pool-operator-local-sample", "D273", TOOL, WORKER,
        "executes the exact wave-18-head sample in Docker and installs a receipt; needs the exact "
        "image or one network-using image build, starts a container and regenerates the sample"),
    # D286: exact wave-20-head operator execution evidence, still sample-only
    row("repro-pool-w20-currenthead-evidence-check", "D286", CHECK, RECEIPT,
        "recomputes the wave-20 packet and matrix, validates the exact local sample report/binding/receipt "
        "and keeps exact full-pool/third-party evidence absent while the later hosted sample stays "
        "current-input non-exact; runs no docker, no GitHub API, no Tesseract and no world regeneration; seconds"),
    row("repro-pool-w20-currenthead-evidence-build", "D286", BUILDER, WORKER,
        "writes only the static execution packet and wave-20 evidence matrix, never the execution report "
        "or receipt"),
    # D298: exact wave-21-head operator execution evidence and current-target third-party readiness
    row("repro-pool-w21-currenthead-evidence-check", "D298", CHECK, RECEIPT,
        "recomputes the wave-21 packet and matrix, validates the exact local sample report/binding/receipt "
        "and keeps exact full-pool/third-party evidence absent while the later hosted sample stays "
        "current-input non-exact; runs no docker, no GitHub API, no Tesseract and no world regeneration; seconds"),
    row("repro-pool-w21-currenthead-evidence-build", "D298", BUILDER, WORKER,
        "writes only the static execution packet and wave-21 evidence matrix, never the execution report "
        "or receipt"),
    # D311: pinned hosted/manual dispatch intake evidence; the intake itself is not hosted execution
    row("hosted-container-dispatch-intake-check", "D311", CHECK, RECEIPT,
        "recomputes the pinned intake report from the committed read-only observation and git objects; "
        "runs no network, docker, workflow dispatch, Tesseract or world regeneration; seconds"),
    row("hosted-container-dispatch-intake", "D311", BUILDER, WORKER,
        "writes the deterministic dispatch-intake report from the pinned observation; contacts nothing"),
    row("hosted-container-dispatch-intake-observe", "D311", TOOL, WORKER,
        "read-only GitHub API/git-ls-remote observation of mutable hosted intake state; never dispatches "
        "or writes a remote ref, but contacts the network and rewrites the pinned observation"),
    row("thirdparty-w21-readiness-check", "D298", CHECK, RECEIPT,
        "recomputes the exact wave-21 third-party readiness packet and keeps it readiness-only with no "
        "execution, attestation or third-party evidence; clones nothing, runs no docker, validation tier "
        "or world regeneration; seconds"),
    row("thirdparty-w21-readiness", "D298", BUILDER, WORKER,
        "writes only the exact wave-21 third-party readiness packet"),
    # D310: exact wave-22-head bounded local full-pool execution evidence
    row("repro-pool-w22-currenthead-evidence-check", "D310", CHECK, RECEIPT,
        "recomputes the wave-22 packet, prior-sample harvest and matrix, validates the exact local full "
        "report/binding/receipt, keeps third-party evidence absent and keeps the later hosted sample "
        "current-input non-exact; runs no docker, no GitHub API, no Tesseract and no world regeneration; seconds"),
    row("repro-pool-w22-currenthead-evidence-build", "D310", BUILDER, WORKER,
        "writes only the static execution packet, prior-sample harvest and wave-22 evidence matrix, never "
        "the execution report or receipt"),
    row("repro-pool-w22-currenthead-local-full", "D310", TOOL, WORKER,
        "executes the exact wave-22-head full pool in Docker bounded to two CPUs/workers and installs a receipt; "
        "needs the exact image or one network-using image build, starts a container and regenerates every selected world"),
    # D321: executed branch-scoped GitHub-hosted sample evidence, still sample-only
    row("hosted-container-push-execution-check", "D321", CHECK, RECEIPT,
        "recomputes the preserved GitHub-hosted exact-commit sample container binding against the pinned "
        "read-only Actions observations and keeps it neither full-pool nor third-party evidence; runs no "
        "network, docker, Tesseract or world regeneration; seconds"),
    # D336: executed branch-scoped GitHub-hosted exact wave-24 full-pool evidence
    row("hosted-container-exactw24-full-execution-check", "D336", CHECK, RECEIPT,
        "recomputes the preserved GitHub-hosted exact wave-24 full-pool container binding against the pinned "
        "read-only Actions observations and keeps it neither third-party, independent-operator, arbitrary-machine "
        "nor later-commit evidence; runs no network, docker, Tesseract or world regeneration; seconds"),
    # D342: executed branch-scoped GitHub-hosted exact wave-25 full-pool evidence
    row("hosted-container-exactw25-full-execution-check", "D342", CHECK, RECEIPT,
        "recomputes the preserved GitHub-hosted exact wave-25 full-pool container binding against the pinned "
        "read-only Actions observations and keeps it neither third-party, independent-operator, arbitrary-machine "
        "nor later-commit evidence; runs no network, docker, Tesseract or world regeneration; seconds"),
    # D356: executed branch-scoped GitHub-hosted exact wave-26 full-pool evidence
    row("hosted-container-exactw26-full-execution-check", "D356", CHECK, RECEIPT,
        "recomputes the preserved GitHub-hosted exact wave-26 full-pool container binding against the pinned "
        "read-only Actions observations and keeps it neither third-party, independent-operator, arbitrary-machine "
        "nor later-commit evidence; runs no network, docker, Tesseract or world regeneration; seconds"),
    # D368: executed branch-scoped GitHub-hosted exact wave-27 full-pool evidence
    row("hosted-container-exactw27-full-execution-check", "D368", CHECK, RECEIPT,
        "recomputes the preserved GitHub-hosted exact wave-27 full-pool container binding against the pinned "
        "read-only Actions observations and keeps it neither third-party, independent-operator, arbitrary-machine "
        "nor later-commit evidence; runs no network, docker, Tesseract or world regeneration; seconds"),
    row("hosted-validation-w25-trigger-red-evidence-check", "D336", CHECK, WORKER,
        "read-only offline check of the byte-stored red ordinary-validation evidence; the intake imports "
        "final-head machinery under results/ci/, so it is blocked from the receipt tier it otherwise fits; "
        "runs no network or validation; seconds",
        wanted=RECEIPT),
    row("hosted-validation-w25-exactfinalhead-green-evidence-check", "D341", CHECK, WORKER,
        "read-only offline check of the byte-stored green ordinary-validation evidence of the exact "
        "wave-25 final head; the intake imports final-head machinery under results/ci/, so it is blocked "
        "from the receipt tier it otherwise fits; runs no network or validation; seconds",
        wanted=RECEIPT),
    # D312: the synthetic scratch execution-proof contract of that packet
    row("thirdparty-execution-proof-check", "D312", CHECK, RECEIPT,
        "recomputes the execution-proof contract and keeps capture/intake rehearsal, synthetic schema fixture, "
        "attestation and third-party evidence boundaries distinct; clones nothing, runs no rehearsal, docker, "
        "validation tier or world regeneration; seconds"),
    row("thirdparty-execution-proof", "D312", BUILDER, WORKER,
        "writes only the execution-proof contract, never the scratch rehearsal or a schema fixture"),
    # D343: exact wave-25 external replication packet format and negative-state endgame
    row("external-replication-endgame-check", "D343", CHECK, RECEIPT,
        "recomputes the exact wave-25 external replication packet schemas, custody/consequence controls "
        "and exact negative state, and runs mutation controls in memory; clones nothing, runs no network, "
        "docker, validation tier, rehearsal or world regeneration; seconds"),
    row("external-replication-endgame", "D343", BUILDER, WORKER,
        "writes only the external replication packet artifacts, never an attestation, capture rehearsal or submission"),
    # D203: the hand-over of the slot
    row("slot-handover-rehearsal-check", "D203", CHECK, WORKER,
        "reads and rehearses on results/ci/, so no receipt covers it. The wave-16 experiment is of "
        "entry-program bytes before the wave-17 hand-over pin was typed and is superseded under the "
        "byte-applicability rule. D253 pins why no current-byte experiment could exist at the wave-17 "
        "post-integration state (results/lane_check_tier/W17_CLOSEDWAVE_DEBT.md); a closed-wave "
        "experiment of the current bytes is still owed",
        wanted=CLOSED),
    row("slot-handover-rehearsal", "D203", BUILDER, WORKER, "writes the rehearsal record"),
    row("slot-handover-plan", "D203", TOOL, WORKER, "prints the steps of the hand-over; judges nothing, writes nothing"),
    row("final-head-carry-out", "D203", TOOL, WORKER, "needs BUNDLE=<file>; writes a ref of the clone"),
    row("final-head-carry-in", "D203", TOOL, WORKER,
        "reads refs under refs/malha/ of the clone, which a fresh clone does not hold; FETCH=1 "
        "fetches them from origin without moving a branch"),
    # D204: every attempt of a stored hosted run
    row("run-attempts-check", "D204", CHECK, SUITE,
        "the suite runs the same all-pinned-waves check and byte comparison; its records are under "
        "results/ci/run_attempts/, so it is not a receipt-tier step, and the test file is in the tier of D167",
        test="tests/test_run_attempts.py::test_every_pinned_attempt_store_is_what_run_attempts_check_reads"),
    row("run-attempts", "D204", TOOL, WORKER, "needs GITHUB_TOKEN and the network; writes the stored attempts"),
    row("run-attempts-dry-run", "D204", TOOL, WORKER, "needs GITHUB_TOKEN and the network; writes nothing"),
    # D205: the census of the revenue-field report in two tiers
    row("revenue-field-deepening-census-check", "D205", CHECK, SUITE,
        "the suite runs the same function on the committed tree; it reads prose under results/ci/ (and "
        "counts none of it), so it is not a step of a receipt",
        test="tests/test_revenue_field_decision_deepening.py::test_the_census_of_the_report_is_this_trees"),
    # D206, D207: the wording of the H5 slice without the date-format class
    row("h5-first-read-wording-check", "D206", CHECK, RECEIPT,
        "writes nothing; reads README.md, llms.txt, the paper, the blog, CITATION.cff, .zenodo.json, "
        "paper/arxiv/ABSTRACT_FIELD.txt and the committed H5 artifacts; seconds"),
    row("h5-first-read-wording", "D206", BUILDER, WORKER, "writes the wording record"),
    row("h5-wording-qualification-check", "D207", CHECK, RECEIPT,
        "writes nothing; reads the paper, the blog, README.md, llms.txt, docs/HANDOFF.md and the committed "
        "H5 artifacts, and the committed PDF where pdftotext is installed; seconds"),
    row("h5-wording-qualification", "D207", BUILDER, WORKER, "writes the qualification record"),
    # D208: the guarded closure of the false-positive adjudication
    row("fp-adjudication-guard-verify", "D208", CHECK, RECEIPT,
        "offline, seconds: the record's rows and every finding of D196 answered by a row"),
    row("fp-adjudication-guard-check", "D208", CHECK, RECEIPT,
        "the byte-for-byte rehearsal is offline, seconds to half a minute, and its probe opens nothing under "
        "results/ci/; the strong check itself is a receipt-tier member beside the seconds-long verify target"),
    row("fp-adjudication-guard", "D208", BUILDER, WORKER, "writes the rehearsal, the audit and the commands"),
    row("fp-adjudication-guard-commands", "D208", TOOL, WORKER,
        "a shell walk on a scratch directory with placeholder codes"),
    row("fp-close-audit", "D208", TOOL, WORKER, "needs A=<id>; prints which gap of D196 a review is in"),
    # D209: the readiness of the seed-521 owner decision
    row("seed521-owner-readiness-check", "D209", CHECK, RECEIPT,
        "read-only, seconds, no clone and no world; its pins are searched outside results/ci/"),
    row("seed521-owner-readiness-build-check", "D209", CHECK, WORKER,
        "walks a scratch clone through every option again (minutes); the read-only check is the tier member"),
    row("seed521-owner-readiness", "D209", BUILDER, WORKER, "writes the report and its document"),
    # D210: the audit of the wave-13 head
    row("w13-adversarial-audit-check", "D210", CHECK, CLOSED,
        "reads the stored hosted run and the attempts under results/ci/, so no receipt covers it; the "
        "wave-16 experiment saw it hold at the receipt commit and at the closed head; "
        "tests/test_w13_adversarial_audit.py reads the committed record in the suite"),
    row("w13-adversarial-audit", "D210", BUILDER, WORKER, "writes the audit record"),
    row("w13-unaggregated-checks", "D210", TOOL, WORKER,
        "an aggregate with prerequisites, written by the audit lane before it knew of the two tiers of D202; "
        "the tiers are the gate, this target is a convenience and is in no gate"),
    # ---- wave-15 lanes ----
    # D212: the row census of the revenue-field lineage in two tiers
    row("revenue-field-lineage-census-check", "D212", CHECK, SUITE,
        "the suite runs the same function on the committed tree; it scans JSON rows under results/ci/ "
        "without counting them, so it is not a step of a receipt",
        test="tests/test_revenue_field_lineage.py::test_the_census_of_the_report_is_this_trees"),
    # D219: the human adjudication operator package
    row("fp-adjudication-human-package-verify", "D219", CHECK, RECEIPT,
        "read-only, seconds: the committed packet, missing-data audit and rehearsal renderings agree; no scratch walk"),
    row("fp-adjudication-human-package-check", "D219", CHECK, RECEIPT,
        "the byte-for-byte synthetic rehearsal is offline, tens of seconds, and its probe opens nothing under "
        "results/ci/; the strong check itself is a receipt-tier member beside the seconds-long verify target"),
    row("fp-adjudication-human-package", "D219", BUILDER, WORKER,
        "writes the operator packet, missing-data audit and rehearsal artifacts"),
    row("fp-adjudication-human-package-audit", "D219", TOOL, WORKER,
        "prints the current missing-data audit; depends on the review state and is for the operator"),
    # D228: execution automation around the human adjudication package
    row("fp-adjudication-execution-automation-verify", "D228", CHECK, RECEIPT,
        "read-only, seconds: the state-dependent artifacts are current and the drill records are coherent; no scratch walk"),
    row("fp-adjudication-execution-owner-preconditions", "D228", OWNER_GATE, RECEIPT,
        "read-only, seconds; shut by design while the owner's decision is absent", expect=2),
    row("fp-adjudication-execution-operator-next", "D228", OWNER_GATE, RECEIPT,
        "read-only, seconds; shut by design while the review waits on the owner", expect=2),
    row("fp-adjudication-execution-automation-check", "D228", CHECK, RECEIPT,
        "repeats the synthetic CSV and rollback drills and compares bytes (tens of seconds); offline, its "
        "probe opened nothing under results/ci/, so the strong check itself is a receipt-tier member beside "
        "the seconds-long verify target"),
    row("fp-adjudication-execution-automation", "D228", BUILDER, WORKER,
        "writes the automation artifacts and refreshes state-dependent D219 renderings"),
    row("fp-adjudication-execution-refresh-audit", "D228", TOOL, WORKER,
        "writes state-dependent generated audit/operator artifacts; depends on the review state and is for the operator"),
    row("fp-adjudication-execution-validate-csv", "D228", TOOL, WORKER,
        "needs SHEET=<issued csv> and FILLED=<returned csv>; prints validation only"),
    row("fp-adjudication-execution-drills", "D228", TOOL, WORKER,
        "repeats the rollback drill matrix on temporary placeholder codes; prints it and writes nothing"),
    # D240: dependency cascades and the exact operator agenda around the human adjudication package
    row("fp-adjudication-owner-cascade-verify", "D240", CHECK, RECEIPT,
        "read-only, seconds: the committed cascade, controls and agenda are current; no scratch walk"),
    row("fp-adjudication-owner-cascade-agenda", "D240", OWNER_GATE, RECEIPT,
        "read-only, seconds; shut by design while the review waits on the owner", expect=2),
    row("fp-adjudication-owner-cascade-check", "D240", CHECK, WORKER,
        "repeats the synthetic artifact-cascade and rollback drills and compares bytes (tens of seconds); the verify target is the tier member"),
    row("fp-adjudication-owner-cascade", "D240", BUILDER, WORKER,
        "writes the dependency cascade, controls, drills and operator agenda"),
    row("fp-adjudication-owner-cascade-refresh", "D240", TOOL, WORKER,
        "writes state-dependent generated readiness artifacts after owner/rater/adjudicator files appear; depends on the review state"),
    row("fp-adjudication-owner-cascade-drills", "D240", TOOL, WORKER,
        "repeats the artifact-appearance and rollback cascade drills on temporary placeholder files; prints them and writes nothing"),
    # D276: execution-packet conformance and blind adjudicator packet infrastructure
    row("fp-adjudication-execution-packet-verify", "D276", CHECK, RECEIPT,
        "read-only, seconds: the committed execution-infrastructure controls and consequence map are current"),
    row("fp-adjudication-execution-packet-check", "D276", CHECK, RECEIPT,
        "recomputes the same conformance controls and compares bytes; the verify target is the tier member"),
    row("fp-adjudication-execution-packet", "D276", BUILDER, WORKER,
        "writes the execution-infrastructure controls and adjudication consequence map"),
    row("fp-adjudication-packet", "D276", TOOL, WORKER,
        "needs SHEET=<issued csv>, SOURCE_PACKET=<verified first packet> and OUT=<new dir>; writes a local adjudicator packet"),
    row("fp-adjudication-packet-verify", "D276", TOOL, WORKER,
        "needs PACKET=<dir>; verifies a local adjudicator packet"),
    # D309: executable blind-labeling workflow operationalization
    row("fp-adjudication-blind-workflow-verify", "D309", CHECK, RECEIPT,
        "read-only, seconds: committed workflow artifacts are current, the scratch interface rehearsal holds and no item id or fixture value is copied"),
    row("fp-adjudication-blind-workflow-check", "D309", CHECK, WORKER,
        "recomputes the same scratch interface rehearsal and compares bytes; the verify target is the tier member"),
    row("fp-adjudication-blind-workflow", "D309", BUILDER, WORKER,
        "writes the executable workflow, import/lock/cascade contracts, owner packet and rehearsal artifacts"),
    row("fp-adjudication-blind-workflow-validate-rater-archive", "D309", TOOL, WORKER,
        "needs ARCHIVE=<tar>, ROLE=<first|second> and AUDITOR=<id>; non-writing operator validation"),
    row("fp-adjudication-blind-workflow-validate-adjudication-csv", "D309", TOOL, WORKER,
        "needs SHEET=<issued csv> and FILLED=<returned csv>; non-writing operator validation"),
    row("fp-adjudication-blind-workflow-cascade-preview", "D309", TOOL, WORKER,
        "prints the current read-only consequence preview; depends on the review state and is for the operator"),
    row("fp-adjudication-blind-workflow-owner-packet", "D309", TOOL, WORKER,
        "needs PACKET_OUT=<new dir>; writes a local owner packet copy"),
    # D323: hash-only human-packet custody/access controls and rehearsal deepened
    row("fp-adjudication-humanpacket-ops-verify", "D323", CHECK, RECEIPT,
        "read-only, seconds: committed custody/access/cascade/runbook artifacts are current, scratch negative controls hold and no item id or fixture alias is copied"),
    row("fp-adjudication-humanpacket-ops-check", "D323", CHECK, WORKER,
        "recomputes the same scratch custody/access/cascade controls and compares bytes; the verify target is the tier member"),
    row("fp-adjudication-humanpacket-ops", "D323", BUILDER, WORKER,
        "writes the packet custody/access controls, cascade controls, rehearsal controls and operations runbook"),
    row("fp-adjudication-humanpacket-custody-event", "D323", TOOL, WORKER,
        "needs EVENT=<json>; validates one hash-only custody event object or chain array and writes nothing"),
    row("fp-adjudication-humanpacket-scan-packet", "D323", TOOL, WORKER,
        "needs ROLE=<first|second|adjudicator> and ROOT=<dir>; non-writing path-boundary preflight"),
    row("fp-adjudication-humanpacket-export", "D323", TOOL, WORKER,
        "needs PACKET_OUT=<new dir>; writes a local operations card export"),
    # D335: cross-cascade open owner/FP/HF/external-evidence endgame binder
    row("owner-fp-hf-endgame-check", "D335", CHECK, RECEIPT,
        "read-only, seconds: regenerates the cross-cascade binder in memory, byte-checks it, verifies upstream "
        "pins, open owner/slot/attestation states, the non-publication HF boundary, the live pre-label FP "
        "file-name boundary and every synthetic negative control"),
    row("owner-fp-hf-endgame", "D335", BUILDER, WORKER,
        "writes the cross-cascade endgame binder, rendering and README; makes no decision or capture"),
    # D344: executable phase-aware owner/FP admission, blind-transition and cascade barriers
    row("owner-fp-execution-barrier-check", "D344", CHECK, RECEIPT,
        "read-only, seconds: regenerates the hash-only owner-action admission, blind-stage transition "
        "and human-packet cascade barrier harness in memory, byte-checks it, verifies upstream pins, "
        "open states, synthetic drills and negative controls; opens nothing under results/ci/"),
    row("owner-fp-execution-barrier", "D344", BUILDER, WORKER,
        "writes the barrier harness, rendering and README; makes no decision, label, attestation, "
        "capture, review or authorization"),
    # D357: exhaustive endgame orchestration over the still-open owner/FP evidence machinery
    row("owner-fp-endgame-orchestration-check", "D357", CHECK, RECEIPT,
        "read-only, seconds: regenerates the owner-option shape matrix, conditional blind routes, "
        "cascade fixture states and operator-card boundary in memory, byte-checks them, verifies "
        "upstream pins, open states, synthetic simulations and negative controls; opens nothing under results/ci/"),
    row("owner-fp-endgame-orchestration", "D357", BUILDER, WORKER,
        "writes the endgame orchestration, rendering, README and verification shell; makes no decision, "
        "label, attestation, capture, review or authorization"),
    # D220: the execution package of the revenue-field choice, deepened
    row("revenue-field-execution-check", "D220", CHECK, SUITE,
        "the suite runs the same function on the committed tree; the scan opens no file under results/ci/ "
        "(they are excluded by prefix, as in D205). It is not placed in the receipt tier because it is a "
        "census of the whole tracked tree: a lane that adds a file pinning a hash of an edited file makes "
        "the committed report stale, and a receipt of a merged head would then be red for a reason a lane "
        "check repair commit handles in the suite (`make revenue-field-execution`, seconds)",
        test="tests/test_revenue_field_execution_deepening.py::test_the_committed_files_are_what_the_script_writes_now"),
    row("revenue-field-execution", "D220", BUILDER, WORKER, "writes the report and its document"),
    # D229: the cascade freshness detector and ordering rehearsal; D246 adds the seed-521 chain
    row("revenue-field-cascade-check", "D229", CHECK, SUITE,
        "the suite runs the same cascade detector on the committed tree; the detector scans the closing slot "
        "without counting it, so it is not a receipt-tier step, and the test file is in the tier of D167",
        test="tests/test_revenue_field_execution_deepening.py::test_the_cascade_report_is_what_the_script_writes_now"),
    row("revenue-field-cascade", "D229", BUILDER, WORKER, "writes the cascade report"),
    # D221: the audit of the wave-14 head
    row("w14-adversarial-audit-check", "D221", CHECK, CLOSED,
        "reads the stored hosted run, the closing ledger and committed final-head export evidence under "
        "results/ci/ or derived from it, so no receipt covers it; the wave-16 experiment saw it hold at "
        "the receipt commit and at the closed head; tests/test_w14_adversarial_audit.py reads the committed "
        "record in the suite"),
    row("w14-adversarial-audit", "D221", BUILDER, WORKER, "writes the audit record"),
    # D226: completion semantics of step_failed closure-ledger rows
    row("closure-step-semantics-check", "D226", CHECK, SUITE,
        "the suite runs the same read-only check on the committed migration artifact; it reads the "
        "closing ledger under results/ci/, so it is not a receipt-tier member, and the target would "
        "repeat the suite test",
        test="tests/test_closure_step_semantics.py::test_committed_w15_migration_distinguishes_the_stopped_early_rows_without_rewriting_closure_evidence"),
    row("closure-step-semantics", "D226", BUILDER, WORKER,
        "writes the machine-readable migration artifact and its Markdown rendering"),
    # D227: pinned observations of final-head transport refs
    row("final-head-transport-observe", "D227", TOOL, WORKER,
        "needs a remote advertisement and writes one dated observation outside the tree; evidence collection, "
        "not a validation gate"),
    row("final-head-transport-pin", "D227", TOOL, WORKER,
        "needs OBSERVATION=<file> and writes the pinned observation plus its owned closure-scope cascade into the tree"),
    row("final-head-transport-check", "D227", CHECK, SUITE,
        "the suite runs the same committed-pin check, which now also requires the closure-scope rendering current; "
        "it reads git objects, the tracked final-head store and results/ci/final_head_transport/, so it is not a "
        "receipt-tier step, and the test file is in the tier of D167",
        test="tests/test_final_head_transport.py::test_the_committed_pin_scope_and_red_final_head_rows_hold"),
    row("final-head-transport-scope", "D227", BUILDER, WORKER,
        "writes the closure-scope rendering"),
    row("final-head-transport-scope-check", "D227", CHECK, SUITE,
        "the suite runs the same pinned-observation rendering comparison; it reads results/ci/final_head_transport/, "
        "so it is not a receipt-tier step, and the test file is in the tier of D167",
        test="tests/test_final_head_transport.py::test_the_committed_pin_scope_and_red_final_head_rows_hold"),
    # D230: the seed-521 decision-consequence ledger
    row("seed521-decision-consequence-check", "D230", CHECK, RECEIPT,
        "read-only, seconds: regenerates the consequence ledger in memory, resolves every evidence pointer, "
        "and opens nothing under results/ci/"),
    row("seed521-decision-consequence", "D230", BUILDER, WORKER,
        "writes the consequence report and its document"),
    # D239: owner execution readiness for seed 521
    row("seed521-execution-readiness-check", "D239", CHECK, RECEIPT,
        "read-only, seconds: regenerates the execution-readiness packet in memory, resolves every evidence "
        "pointer, checks the patch inventory and missing-evidence matrix, and opens nothing under results/ci/"),
    row("seed521-execution-readiness", "D239", BUILDER, WORKER,
        "writes the execution-readiness report and its document"),
    # D231: the audit of the wave-15 head
    row("w15-adversarial-audit-check", "D231", CHECK, CLOSED,
        "reads the committed detailed final-run observation, the closing ledger and committed final-head "
        "export evidence under results/ci/ or derived from it, so no receipt covers it; the wave-16 experiment "
        "saw it hold at the receipt commit and at the closed head; tests/test_w15_adversarial_audit.py reads "
        "the committed record in the suite"),
    row("w15-adversarial-audit", "D231", BUILDER, WORKER, "writes the audit record"),
    # D236: the audit of the wave-16 head
    row("w16-adversarial-audit-check", "D236", CHECK, RECEIPT,
        "read-only, seconds: the historical wave-16 files it reads are git blobs of the audited head, not "
        "the moving results/ci/ slot; its probe opens nothing under results/ci/, and the suite reads the "
        "committed record too"),
    row("w16-adversarial-audit", "D236", BUILDER, WORKER, "writes the audit record"),
    # D254: the audit of the wave-17 head
    row("w17-adversarial-audit-check", "D254", CHECK, SUITE,
        "the suite runs the same read-only check on the committed audit; it reads stored red final-head "
        "evidence under results/ci/, so it is not a receipt-tier member, and the target would repeat the "
        "suite test",
        test="tests/test_w17_adversarial_audit.py::test_the_committed_record_is_current_and_is_its_rendering"),
    row("w17-adversarial-audit", "D254", BUILDER, WORKER, "writes the audit record"),
    # D261: the audit of the wave-18 head
    row("w18-adversarial-audit-check", "D261", CHECK, SUITE,
        "the suite runs the same read-only check on the committed audit; it reads stored red final-head "
        "and run-attempt evidence under results/ci/, so it is not a receipt-tier member, and the target "
        "would repeat the suite test",
        test="tests/test_w18_adversarial_audit.py::test_the_committed_record_is_current_and_is_its_rendering"),
    row("w18-adversarial-audit", "D261", BUILDER, WORKER, "writes the audit record"),
    # D279: the audit of the ready wave-19 head
    row("w19-ready-verifier-audit-check", "D279", CHECK, SUITE,
        "the suite runs the same read-only check on the committed audit; the target would repeat the "
        "suite test. The audit reads committed hosted evidence under results/audit/ and immutable git "
        "blobs of the audited head, including historical results/ci/ blobs, not the moving slot",
        test="tests/test_w19_ready_verifier_audit.py::test_the_committed_record_is_current_and_is_its_rendering"),
    row("w19-ready-verifier-audit", "D279", BUILDER, WORKER, "writes the audit record"),
    # D238: exact-final-head local-row export tracking
    row("final-head-export-tracking-check", "D238", CHECK, SUITE,
        "the suite runs the same read-only check on the committed tracking record; it reads the "
        "append-only export store and transport pins under results/ci/, so it is not a receipt-tier "
        "member, and the target would repeat the suite test",
        test="tests/test_final_head_export_tracking.py::test_committed_wave16_tracking_record_is_current_and_the_non_evidence_close_is_visible"),
    row("final-head-export-tracking", "D238", BUILDER, WORKER,
        "writes the tracking record and its Markdown rendering"),
    # D241/D244/D275: the consolidated owner-decision execution dossier, its dependency fixed point
    # and the operator external-evidence packet derived from it.
    row("owner-decision-dossier-check", "D241", CHECK, RECEIPT,
        "read-only, seconds: regenerates the dossier, scratch fixed-point rehearsal and operator evidence "
        "packet in memory, byte-checks the outputs, resolves stable artifact hashes outside results/ci/, "
        "keeps closure-phase dependencies unpinned, requires unfilled attestation/evidence slots and refuses "
        "a hidden decision or weakened guarded close"),
    row("owner-decision-dossier", "D241", BUILDER, WORKER,
        "writes the consolidated dossier, its rendering, the fixed-point rehearsal artifacts and the "
        "operator external-evidence packet"),
    # D242: statistical deepening of the H5 decomposition
    row("h5-statistical-check", "D242", CHECK, RECEIPT,
        "offline, under a minute: rebuilds the committed artifact and summary in memory and compares bytes; "
        "its probe opens nothing under results/ci/"),
    row("h5-statistical", "D242", BUILDER, WORKER, "writes the statistical-deepening artifact and summary"),
    # D272: exact current-head hosted receipt closure machinery
    row("ci-receipt-closure-check", "D272", CHECK, SUITE,
        "the suite byte-checks the committed ordering artifact and rehearsal controls; the artifact lives "
        "under results/ci/ and the target would repeat the suite test",
        test="tests/test_ci_receipt_closure.py::test_the_committed_artifacts_are_what_the_script_writes"),
    row("ci-receipt-closure-build", "D272", BUILDER, WORKER,
        "writes the generated exact-CI-receipt closure ordering artifacts; never writes a receipt"),
    row("ci-receipt-closure-plan", "D272", TOOL, WORKER,
        "prints the exact closure ordering and wave-19 diagnosis for the operator; writes nothing"),
    row("ci-receipt-closure-fetch-dry-run", "D272", TOOL, WORKER,
        "validates a live exact hosted fetch in memory or writes explicit metadata; needs network/token"),
    # D249: the safe endgame order from the red open wave-17 state
    row("closure-endgame-check", "D249", CHECK, SUITE,
        "the suite byte-checks the committed ordering artifact and exercises the rehearsal; it reads the "
        "closure ledger, slot and run-attempt pin under results/ci/, so it is not a receipt-tier member, "
        "and the target would repeat the suite test",
        test="tests/test_closure_endgame.py::test_the_committed_endgame_artifacts_are_what_the_script_writes"),
    row("closure-endgame-build", "D249", BUILDER, WORKER,
        "writes the ordering artifact, its rendering and the operator commands"),
    row("closure-endgame-plan", "D249", TOOL, WORKER,
        "prints the ordering for the operator; judges nothing and writes nothing"),
    # D263: closed-wave lane-check completion readiness without promotion
    row("lane-closedwave-debt-check", "D263", CHECK, SUITE,
        "the suite byte-checks the pinned wave-17 non-applicability record; the record is built from "
        "immutable git objects rather than the moving results/ci/ slot, and the target would repeat the suite test",
        test="tests/test_lane_closedwave_debt.py::test_the_committed_non_applicability_record_is_what_the_script_writes_from_the_pin"),
    row("lane-closedwave-readiness-check", "D263", CHECK, SUITE,
        "the suite byte-checks the pinned readiness artifact and its false-promotion refusals; the artifact is "
        "built from immutable git objects rather than the moving results/ci/ slot, and the target would repeat the suite test",
        test="tests/test_lane_closedwave_readiness.py::test_the_committed_readiness_record_is_what_the_script_writes_from_the_pin"),
    row("lane-closedwave-readiness", "D263", BUILDER, WORKER,
        "writes the pinned readiness JSON and Markdown"),
    row("lane-closedwave-readiness-scan", "D263", TOOL, WORKER,
        "prints a read-only live scan for the operator; writes nothing and never promotes a check"),
    # D274: the exact runner boundary for the debt D263 can only scan
    row("lane-closedwave-experiment-plan", "D274", TOOL, WORKER,
        "prints the validated-pair/current-byte execution plan for the operator; runs no check, writes nothing "
        "and never promotes a target"),
    row("lane-closedwave-experiment", "D274", BUILDER, WORKER,
        "when a validated closed-wave pair exists, writes the D202 experiment shard for exactly the ready "
        "current-byte debt targets; refuses stale bytes and false promotions and never edits placements"),
    # D277: the credential-bound GitHub/HF publication evidence package
    row("publication-evidence-package-check", "D277", CHECK, RECEIPT,
        "read-only, seconds: fixed-point-safe integrity validation of the committed "
        "checksum/provenance/dry-run snapshot, not a freshness proof; opens nothing under results/ci/, "
        "contacts no remote and reads no credential"),
    row("publication-evidence-package", "D277", BUILDER, WORKER,
        "writes the evidence package and runs the loopback GitHub CLI probe with a marked non-credential"),
    # D372: the generated followers of the D369 packet, to a fixed point in a derived order
    row("d369-follower-fixedpoint-check", "D372", CHECK, SUITE,
        "the suite runs the same function on the committed tree; it reruns the check of every owning program "
        "of the D369 follower chain, each of which is already a receipt-tier or suite member, so a second "
        "receipt step would only repeat them; the record it reads holds no hash and opens nothing under results/ci/",
        test="tests/test_d369_follower_fixedpoint.py::test_the_committed_record_is_the_current_fixed_point"),
    row("d369-follower-fixedpoint", "D372", BUILDER, WORKER,
        "runs the owning programs of stale stages in the derived order, then every builder once more as the "
        "idempotence proof, and writes the run record; writes no follower itself"),
    row("d369-follower-fixedpoint-plan", "D372", TOOL, WORKER,
        "prints the derived edges and order and the stale stages; judges nothing and writes nothing"),
]
OWN_TARGETS = ("lane-check-tier", "lane-check-tier-closed", "lane-check-tier-plan", "lane-check-tier-probe",
               "lane-check-tier-experiment", "lane-check-tier-controls", "lane-check-tier-build",
               "lane-check-tier-check")


# D223: a worker_only row is not a residual bucket. It carries one machine-checked
# justification of a closed enumeration. Builders and tools are not failed checks; only a
# row whose role is `check` is a check left outside the aggregate tiers.
BUILDER_WRITES = "builder_writes_artifacts"
TOOL_NEEDS_ARGUMENT = "tool_needs_argument"
TOOL_HOST_OR_NETWORK = "tool_host_or_network"
TOOL_CLONE_STATE = "tool_clone_state"
TOOL_OPERATOR_CONVENIENCE = "tool_operator_convenience"
TOOL_SUPERSEDED_AGGREGATE = "tool_superseded_aggregate"
COVERED_STRONG_CHECK = "covered_strong_check"
AWAITING_CLOSED_EXPERIMENT = "awaiting_closed_experiment"
RECEIPT_BLOCKED_BY_RESULTS_CI = "receipt_blocked_by_results_ci"
TOOL_KINDS = {TOOL_NEEDS_ARGUMENT, TOOL_HOST_OR_NETWORK, TOOL_CLONE_STATE,
              TOOL_OPERATOR_CONVENIENCE, TOOL_SUPERSEDED_AGGREGATE}
CHECK_WORKER_KINDS = {COVERED_STRONG_CHECK, AWAITING_CLOSED_EXPERIMENT, RECEIPT_BLOCKED_BY_RESULTS_CI}
WORKER_KIND_ROLE = {BUILDER: {BUILDER_WRITES}, TOOL: TOOL_KINDS, CHECK: CHECK_WORKER_KINDS,
                    OWNER_GATE: set()}
AGGREGATE_PLACEMENTS = (RECEIPT, CLOSED, EXISTING, SUITE)

# The reason each worker_only row is outside the tiers. `covered_by` names the aggregate
# member that already covers the same artifact when the row is a slower byte-for-byte or
# scratch-clone recomputation; it is not a permission to drop the stronger check.
WORKER_JUSTIFICATIONS = {
    "final-head-export-rehearsal": {"kind": BUILDER_WRITES},
    "final-head-export": {"kind": TOOL_CLONE_STATE},
    "final-head-export-verify": {"kind": TOOL_NEEDS_ARGUMENT},
    "final-head-export-store": {"kind": TOOL_NEEDS_ARGUMENT},
    "w12-adversarial-audit": {"kind": BUILDER_WRITES},
    "repro-pool-status": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "repro-pool-probe": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-receipt": {"kind": TOOL_HOST_OR_NETWORK},
    "fp-adjudication-absence": {"kind": BUILDER_WRITES},
    "fp-adjudication-absence-commands": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "revenue-field-deepening": {"kind": BUILDER_WRITES},
    "seed521-blast-radius-build-check": {"kind": COVERED_STRONG_CHECK,
                                          "covered_by": "seed521-blast-radius-check"},
    "seed521-blast-radius": {"kind": BUILDER_WRITES},
    "seed521-execution-readiness": {"kind": BUILDER_WRITES},
    "repro-pool-container-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "repro-pool-container-preflight": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-container-build": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-container-receipt": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-full-receipt": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-container-full-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "repro-pool-container-full-receipt": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-container-readiness": {"kind": BUILDER_WRITES},
    "repro-pool-execution-packet": {"kind": BUILDER_WRITES},
    "repro-pool-operator-execution-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "repro-pool-operator-local-sample": {"kind": TOOL_HOST_OR_NETWORK},
    "repro-pool-w20-currenthead-evidence-build": {"kind": BUILDER_WRITES},
    "repro-pool-w21-currenthead-evidence-build": {"kind": BUILDER_WRITES},
    "repro-pool-w22-currenthead-evidence-build": {"kind": BUILDER_WRITES},
    "repro-pool-w22-currenthead-local-full": {"kind": TOOL_HOST_OR_NETWORK},
    "hosted-container-dispatch-intake": {"kind": BUILDER_WRITES},
    "hosted-container-dispatch-intake-observe": {"kind": TOOL_HOST_OR_NETWORK},
    "hosted-validation-w25-trigger-red-evidence-check": {"kind": RECEIPT_BLOCKED_BY_RESULTS_CI},
    "hosted-validation-w25-exactfinalhead-green-evidence-check": {"kind": RECEIPT_BLOCKED_BY_RESULTS_CI},
    "thirdparty-w21-readiness": {"kind": BUILDER_WRITES},
    "thirdparty-execution-proof": {"kind": BUILDER_WRITES},
    "external-replication-endgame": {"kind": BUILDER_WRITES},
    "paper-pdf": {"kind": BUILDER_WRITES},
    "slot-handover-rehearsal-check": {"kind": AWAITING_CLOSED_EXPERIMENT},
    "final-head-export-rehearsal-check": {"kind": COVERED_STRONG_CHECK,
                                           "covered_by": "final-head-local-check"},
    "slot-handover-rehearsal": {"kind": BUILDER_WRITES},
    "slot-handover-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "final-head-carry-out": {"kind": TOOL_NEEDS_ARGUMENT},
    "final-head-carry-in": {"kind": TOOL_CLONE_STATE},
    "run-attempts": {"kind": TOOL_HOST_OR_NETWORK},
    "run-attempts-dry-run": {"kind": TOOL_HOST_OR_NETWORK},
    "h5-first-read-wording": {"kind": BUILDER_WRITES},
    "h5-wording-qualification": {"kind": BUILDER_WRITES},
    "fp-adjudication-guard": {"kind": BUILDER_WRITES},
    "fp-adjudication-guard-commands": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-close-audit": {"kind": TOOL_NEEDS_ARGUMENT},
    "seed521-owner-readiness-build-check": {"kind": COVERED_STRONG_CHECK,
                                             "covered_by": "seed521-owner-readiness-check"},
    "seed521-owner-readiness": {"kind": BUILDER_WRITES},
    "w13-adversarial-audit": {"kind": BUILDER_WRITES},
    "w13-unaggregated-checks": {"kind": TOOL_SUPERSEDED_AGGREGATE},
    "fp-adjudication-human-package": {"kind": BUILDER_WRITES},
    "fp-adjudication-human-package-audit": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "revenue-field-execution": {"kind": BUILDER_WRITES},
    "w14-adversarial-audit": {"kind": BUILDER_WRITES},
    "closure-step-semantics": {"kind": BUILDER_WRITES},
    "final-head-transport-observe": {"kind": TOOL_HOST_OR_NETWORK},
    "final-head-transport-pin": {"kind": TOOL_NEEDS_ARGUMENT},
    "final-head-transport-scope": {"kind": BUILDER_WRITES},
    "fp-adjudication-execution-automation": {"kind": BUILDER_WRITES},
    "fp-adjudication-execution-refresh-audit": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-adjudication-execution-validate-csv": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-execution-drills": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-adjudication-owner-cascade-check": {"kind": COVERED_STRONG_CHECK,
                                             "covered_by": "fp-adjudication-owner-cascade-verify"},
    "fp-adjudication-owner-cascade": {"kind": BUILDER_WRITES},
    "fp-adjudication-owner-cascade-refresh": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-adjudication-owner-cascade-drills": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-adjudication-execution-packet": {"kind": BUILDER_WRITES},
    "fp-adjudication-packet": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-packet-verify": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-blind-workflow-check": {"kind": COVERED_STRONG_CHECK,
                                            "covered_by": "fp-adjudication-blind-workflow-verify"},
    "fp-adjudication-blind-workflow": {"kind": BUILDER_WRITES},
    "fp-adjudication-blind-workflow-validate-rater-archive": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-blind-workflow-validate-adjudication-csv": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-blind-workflow-cascade-preview": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "fp-adjudication-blind-workflow-owner-packet": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-humanpacket-ops-check": {"kind": COVERED_STRONG_CHECK,
                                              "covered_by": "fp-adjudication-humanpacket-ops-verify"},
    "fp-adjudication-humanpacket-ops": {"kind": BUILDER_WRITES},
    "fp-adjudication-humanpacket-custody-event": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-humanpacket-scan-packet": {"kind": TOOL_NEEDS_ARGUMENT},
    "fp-adjudication-humanpacket-export": {"kind": TOOL_NEEDS_ARGUMENT},
    "owner-fp-hf-endgame": {"kind": BUILDER_WRITES},
    "owner-fp-execution-barrier": {"kind": BUILDER_WRITES},
    "owner-fp-endgame-orchestration": {"kind": BUILDER_WRITES},
    "revenue-field-cascade": {"kind": BUILDER_WRITES},
    "seed521-decision-consequence": {"kind": BUILDER_WRITES},
    "w15-adversarial-audit": {"kind": BUILDER_WRITES},
    "w16-adversarial-audit": {"kind": BUILDER_WRITES},
    "w17-adversarial-audit": {"kind": BUILDER_WRITES},
    "w18-adversarial-audit": {"kind": BUILDER_WRITES},
    "w19-ready-verifier-audit": {"kind": BUILDER_WRITES},
    "final-head-export-tracking": {"kind": BUILDER_WRITES},
    "owner-decision-dossier": {"kind": BUILDER_WRITES},
    "h5-statistical": {"kind": BUILDER_WRITES},
    "ci-receipt-closure-build": {"kind": BUILDER_WRITES},
    "ci-receipt-closure-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "ci-receipt-closure-fetch-dry-run": {"kind": TOOL_HOST_OR_NETWORK},
    "closure-endgame-build": {"kind": BUILDER_WRITES},
    "closure-endgame-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "lane-closedwave-readiness": {"kind": BUILDER_WRITES},
    "lane-closedwave-readiness-scan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "lane-closedwave-experiment-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
    "lane-closedwave-experiment": {"kind": BUILDER_WRITES},
    "publication-evidence-package": {"kind": BUILDER_WRITES},
    "d369-follower-fixedpoint": {"kind": BUILDER_WRITES},
    "d369-follower-fixedpoint-plan": {"kind": TOOL_OPERATOR_CONVENIENCE},
}


def _load(rel: str, root: Path = ROOT):
    key = "_lane_check_tier_" + re.sub(r"\W", "_", rel)
    spec = importlib.util.spec_from_file_location(key, root / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


SG = _load("scripts/slot_guard.py")        # the audit hook, the scrubbed environment, the Makefile reader


def dumps(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def git(*args: str, cwd: Path = ROOT) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else ""


def recipe(target: str, targets: dict[str, list[str]]) -> tuple[list[list[str]], str | None]:
    """The recipe lines of a target as argument lists, and why they cannot be run as written."""
    lines = targets.get(target)
    if lines is None:
        return [], "not a target of the Makefile"
    if lines[0].strip():
        return [], f"has prerequisites (`{lines[0].strip()}`): an aggregate, not a leaf"
    cmds = []
    for ln in lines[1:]:
        ln = re.sub(r"\$\(if [^()]*(?:\([^()]*\)[^()]*)*\)", "", ln.lstrip("@")).strip()
        if "$" in ln or "|" in ln or ";" in ln or "&" in ln:
            return [], f"a recipe line needs a variable or a shell: `{ln[:80]}`"
        m = re.match(r"^uv run python (\S+\.py)\b(.*)$", ln)
        if not m:
            return [], f"a recipe line is not `uv run python <program>`: `{ln[:80]}`"
        cmds.append([m.group(1), *shlex.split(m.group(2))])
    return (cmds, None) if cmds else ([], "has no recipe")


def blob_of(rel: str, root: Path = ROOT) -> str | None:
    """The git blob id of the file as the working tree has it."""
    f = root / rel
    if not f.is_file():
        return None
    p = subprocess.run(["git", "hash-object", "--", str(f)], cwd=root, capture_output=True, text=True, check=False)
    return p.stdout.strip() or None


def members(tier: str, table: list[dict] = TABLE) -> list[dict]:
    return [r for r in table if r["placement"] == tier]


def load_json(rel: str, root: Path = ROOT):
    f = root / rel
    return json.loads(f.read_text()) if f.is_file() else None


def experiments(root: Path = ROOT) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((root / OUT_DIR).glob("experiment_*.json"))]


# ------------------------------------------------------------------ experiment evidence at current bytes
def make_targets_from_text(text: str) -> dict[str, list[str]]:
    """The Makefile reader of SG.make_targets, for the Makefile as a commit had it."""
    targets: dict[str, list[str]] = {}
    cur = None
    for ln in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):(?!=)(.*)$", ln)
        if m:
            cur = m.group(1)
            targets[cur] = [m.group(2).split("##")[0]]
        elif ln.startswith("\t") and cur:
            targets[cur].append(ln.strip())
        elif ln.strip() and not ln.startswith("#"):
            cur = None
    return targets


@functools.cache
def make_targets_at(ref: str, root: Path = ROOT) -> dict[str, list[str]] | None:
    p = subprocess.run(["git", "show", f"{ref}:Makefile"], cwd=root, capture_output=True, text=True, check=False)
    return make_targets_from_text(p.stdout) if p.returncode == 0 else None


@functools.cache
def blob_at(ref: str, rel: str, root: Path = ROOT) -> str | None:
    p = subprocess.run(["git", "rev-parse", "--verify", f"{ref}:{rel}"], cwd=root,
                       capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 else None


def experiment_applicability(e: dict, root: Path = ROOT) -> dict[str, bool | None]:
    """Whether each row of an experiment is about the recipe and entry-program bytes this tree has.

    `None` means the clone cannot read the experiment commit (the scratch controls are not git
    repositories) and the row is conservatively treated as applicable. `False` means the recipe or
    one entry program differs, so an old flip cannot bar a repaired program forever and an old hold
    cannot promote it either. Imported modules remain outside this byte comparison, as the probe's
    own limits say.
    """
    old_targets = make_targets_at(e.get("receipt_commit", ""), root)
    now_targets = SG.make_targets(root)
    out = {}
    for p in e.get("targets", []):
        t = p.get("target", "")
        if old_targets is None:
            out[t] = None
            continue
        old_cmds, old_why = recipe(t, old_targets)
        now_cmds, now_why = recipe(t, now_targets)
        if old_why or now_why or old_cmds != now_cmds:
            out[t] = False
            continue
        programs = sorted({c[0] for c in now_cmds})
        out[t] = all(blob_at(e["receipt_commit"], prog, root) == blob_of(prog, root)
                     and blob_of(prog, root) is not None for prog in programs)
    return out


def experiment_verdicts(root: Path = ROOT) -> tuple[dict[str, list[tuple[str, str]]], dict[str, list[tuple[str, str]]]]:
    """(rows about the bytes this tree has, rows superseded by other bytes), by target."""
    current: dict[str, list[tuple[str, str]]] = {}
    superseded: dict[str, list[tuple[str, str]]] = {}
    for e in experiments(root):
        applicable = experiment_applicability(e, root)
        for p in e.get("targets", []):
            dst = superseded if applicable.get(p["target"]) is False else current
            dst.setdefault(p["target"], []).append((p["verdict"], experiment_name(e)))
    return current, superseded


# ------------------------------------------------------------------ the base list
def base_targets_from_git(root: Path = ROOT) -> list[str] | None:
    p = subprocess.run(["git", "show", f"{BASE}:Makefile"], cwd=root, capture_output=True, text=True, check=False)
    if p.returncode != 0:
        return None
    return sorted(set(re.findall(r"^([A-Za-z0-9_-]+):(?!=)", p.stdout, re.MULTILINE)))


# ------------------------------------------------------------------ the probe
def run_program(cmds: list[list[str]], root: Path, python: str, extra_env: dict | None = None,
                timeout: int = MEMBER_TIMEOUT) -> tuple[int | None, list[str]]:
    """Each command of a recipe as `python <program> <args>` at `root`; stops at the first
    that does not exit 0, as make does. Returns the exit code and the first lines said."""
    said: list[str] = []
    for cmd in cmds:
        try:
            p = subprocess.run([python, *cmd], cwd=root, env=SG.child_env(root, extra_env), capture_output=True,
                               text=True, check=False, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, said
        said += [ln.rstrip()[:200].replace(str(root), "<root>") for ln in (p.stdout + p.stderr).splitlines()
                 if ln.strip()][:2]
        if p.returncode != 0:
            return p.returncode, said[:3]
    return 0, said[:3]


def probe_one(cmds: list[list[str]], root: Path, python: str, tmp: Path, tag: str) -> tuple[int | None, list[str]]:
    hook = tmp / "hook"
    hook.mkdir(exist_ok=True)
    (hook / "sitecustomize.py").write_text(SG.HOOK)
    log = tmp / f"{tag}.log"
    env = {SG.ENV_ROOT: str(root.resolve()), SG.ENV_LOG: str(log),
           "PYTHONPATH": f"{hook}{os.pathsep}{root / 'src'}"}
    rc, _ = run_program(cmds, root, python, env)
    opened = sorted({ln.partition("\t")[0] for ln in (log.read_text().splitlines() if log.is_file() else [])})
    return rc, opened


def probe(root: Path = ROOT, table: list[dict] = TABLE, python: str = sys.executable, only: list[str] | None = None,
          out=print) -> dict:
    targets = SG.make_targets(root)
    rows = []
    with tempfile.TemporaryDirectory(prefix="lane-check-tier-") as tmp:
        for i, r in enumerate(table):
            if r["role"] not in (CHECK, OWNER_GATE) or (only and r["target"] not in only):
                continue
            cmds, why = recipe(r["target"], targets)
            if why:
                rows.append({"target": r["target"], "not_run": why})
                continue
            rc, opened = probe_one(cmds, root, python, Path(tmp), str(i))
            kinds: dict[str, int] = {}
            for rel in opened:
                kinds[SG.kind_of(rel)] = kinds.get(SG.kind_of(rel), 0) + 1
            programs = sorted({c[0] for c in cmds})
            rows.append({"target": r["target"], "commands": [" ".join(c) for c in cmds],
                         "program_blobs": {p: blob_of(p, root) for p in programs}, "exit_code": rc,
                         "opened_under_results_ci": opened, "opened_by_kind": dict(sorted(kinds.items())),
                         "opens_results_ci": bool(opened)})
            out(f"  {r['target']}: exit {rc}, opened {len(opened)} files under {CI_DIR}/")
    return {"schema": SCHEMA_PROBE, "decision": DECISION,
            "what": ("each check target's recipe run as `python <program> <args>` under an audit hook that lists "
                     f"the files under {CI_DIR}/ opened by that process and by every Python process it started "
                     "(the hook of D167, scripts/slot_guard.py); not a validation run"),
            "commit": git("rev-parse", "HEAD", cwd=root) or None,
            "paths_changed_outside_this_lane_s_files": sorted(
                ln[3:] for ln in subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True,
                                                text=True, check=False).stdout.splitlines()
                if not _own_path(ln[3:])),
            "targets": rows,
            "limits": ["A reader that is not a Python process (git, grep, a shell) is not seen.",
                       ("The exit code is recorded as it was on this machine; for a row outside a tier it is "
                       "not this record's subject."),
                       ("A row is about the blobs it names; `--check` asks for a new probe of a tier member, or "
                       "of a row that names the tier it wants, when the entry program has other bytes.")]}


def _own_path(rel: str) -> bool:
    return (rel.startswith((OUT_DIR + "/", "results/ci/final_head_export_tracking/", "results/v22_h5_statistical/",
                            "results/owner_decision_execution_dossier/",
                            "results/audit/w19_ready_verifier/",
                            "results/audit/w23_verifier_integration/",
                            "results/repro/pool_env/execution_packet_w20/",
                            "results/repro/pool_env/operator_execution_w20/",
                            "results/repro/pool_env/execution_packet_w21/",
                            "results/repro/pool_env/operator_execution_w21/",
                            "results/repro/pool_env/execution_packet_w22/",
                            "results/repro/pool_env/operator_execution_w22_full/",
                            "results/repro/pool_env/hosted_container_dispatch_intake_w22/",
                            "results/repro/pool_env/hosted_container_w24_sample/",
                            "results/repro/pool_env/hosted_container_w25_exactw24_full/",
                            "results/repro/pool_env/hosted_container_w26_exactw25_full/",
                            "results/repro/pool_env/hosted_container_w27_exactw26_full/",
                            "results/repro/pool_env/hosted_container_w28_exactw27_full/",
                            "results/repro/hosted_validation_w25_trigger_red/",
                            "results/repro/hosted_validation_w25_exactfinalhead_green/",
                            "results/repro/thirdparty_readiness_w21/",
                            "results/repro/thirdparty_execution_proof/",
                            "results/repro/external_replication_endgame/",
                            "results/v24_fp_adjudication_humanpacket_ops/",
                            "results/v25_owner_fp_hf_endgame/",
                            "results/v26_owner_fp_execution_barrier/",
                            "results/v27_owner_fp_endgame_orchestration/"))
            or rel in (DOC, "scripts/lane_check_tier.py", "tests/test_lane_check_tier.py",
                       "docs/REPRO_POOL_RUNBOOK.md",
                       "scripts/hosted_container_dispatch_intake.py",
                       "tests/test_hosted_container_dispatch_intake.py",
                       "scripts/hosted_container_push_execution.py",
                       "tests/test_hosted_container_push_execution.py",
                       ".github/workflows/repro-pool-container-w24-worker.yml",
                       ".github/workflows/repro-pool-container-w25-exactw24-full.yml",
                       ".github/workflows/repro-pool-container-w26-exactw25-full.yml",
                       ".github/workflows/repro-pool-container-w27-exactw26-full.yml",
                       ".github/workflows/repro-pool-container-w28-exactw27-full.yml",
                       "results/repro/pool_env/container_receipt_w24_hosted_sample.json",
                       "results/repro/pool_env/container_receipt_w24_hosted_full.json",
                       "results/repro/pool_env/container_receipt_w25_hosted_full.json",
                       "results/repro/pool_env/container_receipt_w26_hosted_full.json",
                       "results/repro/pool_env/container_receipt_w27_hosted_full.json",
                       "scripts/hosted_container_exactw24_full_execution.py",
                       "tests/test_hosted_container_exactw24_full_execution.py",
                       "scripts/hosted_container_exactw25_full_execution.py",
                       "tests/test_hosted_container_exactw25_full_execution.py",
                       "scripts/hosted_container_exactw26_full_execution.py",
                       "tests/test_hosted_container_exactw26_full_execution.py",
                       "scripts/hosted_container_exactw27_full_execution.py",
                       "tests/test_hosted_container_exactw27_full_execution.py",
                       "scripts/hosted_validation_w25_trigger_red_evidence.py",
                       "tests/test_hosted_validation_w25_trigger_red_evidence.py",
                       "scripts/hosted_validation_w25_exactfinalhead_green_evidence.py",
                       "tests/test_hosted_validation_w25_exactfinalhead_green_evidence.py",
                       "scripts/repro_pool_w21_currenthead_evidence.py",
                       "tests/test_repro_pool_w21_currenthead_evidence.py",
                       "scripts/repro_pool_w22_currenthead_evidence.py",
                       "tests/test_repro_pool_w22_currenthead_evidence.py",
                       "scripts/repro_pool_container_readiness.py",
                       "tests/test_repro_pool_container_readiness.py",
                       "scripts/repro_pool_evidence.py",
                       "tests/test_repro_pool_evidence.py",
                       "tests/test_repro_pool_container.py",
                       "scripts/thirdparty_w21_readiness.py",
                       "tests/test_thirdparty_w21_readiness.py",
                       "scripts/thirdparty_execution_proof.py",
                       "tests/test_thirdparty_execution_proof.py",
                       "scripts/external_replication_endgame.py",
                       "tests/test_external_replication_endgame.py",
                       "scripts/fp_adjudication_humanpacket_ops.py",
                       "tests/test_fp_adjudication_humanpacket_ops.py",
                       "scripts/owner_fp_hf_endgame.py",
                       "tests/test_owner_fp_hf_endgame.py",
                       "scripts/owner_fp_execution_barrier_harness.py",
                       "tests/test_owner_fp_execution_barrier_harness.py",
                       "scripts/owner_fp_endgame_orchestration.py",
                       "tests/test_owner_fp_endgame_orchestration.py",
                       "docs/OWNER_FP_HF_ENDGAME.md",
                       "docs/OWNER_FP_EXECUTION_BARRIER_HARNESS.md",
                       "docs/OWNER_FP_ENDGAME_ORCHESTRATION.md",
                       "docs/W24_FP_ADJUDICATION_HUMANPACKET_OPERATIONALIZATION_REPORT.md",
                       "results/provenance/frozen_bases.json",
                       "results/repro/pool_env/container_evidence_matrix_w16.json",
                       "results/repro/pool_env/container_evidence_matrix_w17.json",
                       "results/repro/pool_env/container_evidence_matrix_w20.json",
                       "results/repro/pool_env/container_evidence_matrix_w21.json",
                       "results/repro/pool_env/container_evidence_matrix_w22.json",
                       "results/repro/pool_env/container_evidence_matrix_w23.json",
                       "results/repro/pool_env/container_evidence_matrix_w24.json",
                       "results/repro/pool_env/container_evidence_matrix_w25.json",
                       "results/repro/pool_env/container_evidence_matrix_w26.json",
                       "results/repro/pool_env/container_evidence_matrix_w27.json",
                       "results/repro/pool_env/container_evidence_matrix_w28.json",
                       "results/repro/pool_env/container_receipt_w28_local_full.json",
                       "results/repro/pool_env/container_receipt_w21_operator_sample.json",
                       "results/repro/pool_env/container_receipt_w22_operator_full.json",
                       "results/repro/pool_env/container_evidence_readiness_w17.json",
                       "results/repro/pool_env/container_evidence_readiness_w17.md",
                       "results/repro/pool_env/container_receipt_w20_operator_sample.json",
                       "scripts/repro_pool_operator_execution.py",
                       "scripts/repro_pool_w20_currenthead_evidence.py",
                       "tests/test_repro_pool_w20_currenthead_evidence.py",
                       "scripts/w19_ready_verifier_audit.py", "tests/test_w19_ready_verifier_audit.py",
                       "scripts/w23_verifier_integration_audit.py", "tests/test_w23_verifier_integration_audit.py",
                       "scripts/lane_closedwave_debt.py", "tests/test_lane_closedwave_debt.py",
                       "scripts/lane_closedwave_readiness.py", "tests/test_lane_closedwave_readiness.py",
                       "scripts/lane_closedwave_experiment.py", "tests/test_lane_closedwave_experiment.py",
                       "Makefile", CI_VALIDATE, RUNBOOK, "docs/DECISIONS.md",
                       "docs/CI-COVERAGE.md", "docs/RELEASE_ORDERING.md",
                       "docs/REPRODUCTION.md", "docs/HANDOFF.md",
                       "docs/OWNER_DECISION_EXECUTION_DOSSIER.md",
                       "scripts/owner_decision_execution_dossier.py",
                       "tests/test_owner_decision_execution_dossier.py",
                       "scripts/posthoc_h5_statistical.py", "tests/test_posthoc_h5_statistical.py",
                       "results/ci/final_head_export_tracking.py",
                       "results/ci/final_head_transport.py",
                       "results/ci/final_head_transport/CLOSURE_SCOPE.md",
                       "results/ci/final_head_transport/observations/0bd8fb03f46aabee.json",
                       "tests/test_final_head_export_tracking.py",
                       "tests/test_final_head_transport.py"))


# ------------------------------------------------------------------ the experiment
def holds(rc: int | None, expect: int) -> bool:
    return rc is not None and rc == expect


def verdict(a: bool, b: bool) -> str:
    return {(True, True): "holds_at_both", (True, False): "flips_to_fail",
            (False, True): "flips_to_hold", (False, False): "fails_at_both"}[(a, b)]


def experiment(receipt_commit: str, closed_head: str, root: Path = ROOT, table: list[dict] = TABLE,
               python: str = sys.executable, workdir: Path | None = None, only: list[str] | None = None,
               out=print) -> dict:
    """Each check program at the commit the receipts of a closed wave name and at the head
    that wave's order produced. Same contents outside results/ci/, so a check that holds at
    the first and not at the second is one the closing writes move."""
    a, b = (git("rev-parse", f"{c}^{{commit}}", cwd=root) for c in (receipt_commit, closed_head))
    if not a or not b:
        raise SystemExit("lane check tier: a commit of the experiment is not in this clone")
    tmp = Path(workdir or tempfile.mkdtemp(prefix="lane-check-tier-")).resolve()
    tmp.mkdir(parents=True, exist_ok=True)
    clones = {}
    for name, c in (("receipt_commit", a), ("closed_head", b)):
        d = tmp / name
        if d.exists():
            shutil.rmtree(d)
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(root), str(d)], check=True)
        subprocess.run(["git", "checkout", "-q", "-B", "lane-check-tier", c], cwd=d, check=True)
        clones[name] = d
    changed = git("diff", "--name-only", a, b, cwd=root).splitlines()
    rows = []
    for r in table:
        if r["role"] not in (CHECK, OWNER_GATE) or (only and r["target"] not in only):
            continue
        res = {}
        for name, d in clones.items():
            cmds, why = recipe(r["target"], SG.make_targets(d))
            if why:
                res[name] = {"not_run": why}
                continue
            rc, said = run_program(cmds, d, python)
            res[name] = {"exit_code": rc, "says": [s.replace(str(tmp), "<scratch>") for s in said]}
        if any("not_run" in v for v in res.values()):
            rows.append({"target": r["target"], "expect_exit": r["expect_exit"], **res, "verdict": "not_run"})
        else:
            v = verdict(*(holds(res[n]["exit_code"], r["expect_exit"]) for n in ("receipt_commit", "closed_head")))
            rows.append({"target": r["target"], "expect_exit": r["expect_exit"], **res, "verdict": v})
        out(f"  {r['target']}: {rows[-1]['verdict']}")
    rec = {"schema": SCHEMA_EXPERIMENT, "decision": DECISION,
           "what": ("each check target's recipe run as `python <program> <args>` in two scratch clones: the "
                    "commit the receipts of a closed wave name, and the head that wave's closing order "
                    "produced; about the commits named and the programs as they were there, not about HEAD; "
                    "not a validation run"),
           "receipt_commit": a, "closed_head": b,
           "closed_head_descends_from_receipt_commit": subprocess.run(
               ["git", "merge-base", "--is-ancestor", a, b], cwd=root, check=False).returncode == 0,
           "content_tree_sha256": {"receipt_commit": SG.content_digest(a, root),
                                   "closed_head": SG.content_digest(b, root)},
           "same_contents_outside_results_ci": SG.content_digest(a, root) == SG.content_digest(b, root),
           "paths_changed_between": [{"path": p, "kind": SG.kind_of(p) if p.startswith(CI_DIR + "/") else "outside"}
                                     for p in changed],
           "targets": rows, "targets_selected": only,
           "limits": ["The clones are made from this repository's objects and have it as their only remote.",
                      ("A check is read by its exit code against the code the table expects; `says` is the "
                      "first lines it printed."),
                      ("One closed wave. A check that holds at both commits here can still hold a record that "
                      "another wave's closing writes move."),
                      "The interpreter and the installed packages are this machine's, the same in both clones."],
           "tools": {"git": git("--version")}}
    if workdir is None:
        shutil.rmtree(tmp, ignore_errors=True)
    return rec


def experiment_name(rec: dict) -> str:
    return f"experiment_{rec['receipt_commit'][:12]}_{rec['closed_head'][:12]}.json"


def _experiment_selection(rec: dict) -> list[str]:
    return list(rec.get("targets_selected") or [t["target"] for t in rec.get("targets", [])])


def merge_experiment_records(old: dict, new: dict) -> dict:
    """Merge a later shard of the same two-commit experiment into an earlier record.

    Rows are evidence of separate invocations, not of one rerun of the whole table; the
    `merged_from_runs` field says which targets each invocation selected. A repeated target
    is replaced by its newer row, never duplicated. Anything about the commit pair itself
    that differs makes the records unmergeable.
    """
    keys = ("schema", "receipt_commit", "closed_head", "closed_head_descends_from_receipt_commit",
            "content_tree_sha256", "same_contents_outside_results_ci", "paths_changed_between")
    different = [k for k in keys if old.get(k) != new.get(k)]
    if different:
        raise ValueError("not shards of one experiment: " + ", ".join(different))
    fresh = {t["target"]: t for t in new.get("targets", [])}
    if len(fresh) != len(new.get("targets", [])):
        raise ValueError("the new shard names a target twice")
    rows = []
    for t in old.get("targets", []):
        rows.append(fresh.pop(t["target"], t))
    rows += fresh.values()
    prior_runs = old.get("merged_from_runs") or [{"targets_selected": _experiment_selection(old)}]
    runs = [*prior_runs, {"targets_selected": _experiment_selection(new)}]
    merged = dict(new)
    merged["targets"] = rows
    merged["targets_selected"] = sorted({t for run in runs for t in run["targets_selected"]})
    merged["merged_from_runs"] = runs
    limits = list(merged.get("limits", []))
    sharded = ("Rows may come from more than one invocation of the same commit-pair experiment; "
               "merged_from_runs names the targets each invocation selected.")
    if sharded not in limits:
        limits.append(sharded)
    merged["limits"] = limits
    return merged


# ------------------------------------------------------------------ aggregate coverage
def _counts(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items()))


def coverage(root: Path = ROOT, table: list[dict] = TABLE) -> dict:
    """The coverage reading of the table, derived every time; no number is typed."""
    worker = members(WORKER, table)
    worker_checks = [r for r in worker if r["role"] in (CHECK, OWNER_GATE)]
    aggregate = [r for r in table if r["placement"] in AGGREGATE_PLACEMENTS]
    kinds = {r["target"]: (WORKER_JUSTIFICATIONS.get(r["target"]) or {}).get("kind", "unclassified")
             for r in worker}
    check_rows = []
    for r in worker_checks:
        info = WORKER_JUSTIFICATIONS.get(r["target"]) or {}
        row = {"target": r["target"], "decision": r["decision"], "kind": info.get("kind"),
               "wanted": r["wanted"]}
        if info.get("covered_by"):
            row["covered_by"] = info["covered_by"]
        check_rows.append(row)
    return {"schema": SCHEMA_COVERAGE, "decision": COVERAGE_DECISION, "extends": DECISION, "base": BASE,
            "what": ("the aggregate-coverage reading of the lane-check table: which rows run in the receipt "
                     "or closed-head tier, an existing gate or the suite, and why each worker-only row is "
                     "outside; derived from scripts/lane_check_tier.py, with no typed count"),
            "targets": len(table),
            "placements": _counts(r["placement"] for r in table),
            "aggregate_or_suite_targets": len(aggregate),
            "worker_only": {"total": len(worker), "checks": len(worker_checks),
                            "non_checks": len(worker) - len(worker_checks),
                            "by_kind": _counts(kinds.values()),
                            "by_role": _counts(r["role"] for r in worker),
                            "check_rows": check_rows},
            "reading": ["a builder or tool outside the tiers is not an unaggregated check",
                        ("a worker-only check is outside only as a covered stronger recomputation, as a "
                         "results/ci reader waiting for the closed-wave experiment, or as the recorded "
                         "receipt-tier exception"),
                        "the coverage denominator is targets, not checks: most worker-only rows write or operate artifacts",
                        ("the tiers run leaf recipes in table order and never themselves; the closed-head "
                         "tier is ordered before the suite gates, and the negative controls cover recursion, "
                         "ordering, worker-only promotion, experiment sharding and superseded program bytes")]}


def worker_coverage_problems(table: list[dict], probed: dict | None = None, flips: dict | None = None,
                             justifications: dict | None = None) -> list[str]:
    """Machine-checked worker-only justifications. This is what keeps `worker_only` from
    becoming the residual bucket the verifier warned about."""
    probed = probed or {}
    flips = flips or {}
    justifications = WORKER_JUSTIFICATIONS if justifications is None else justifications
    by = {r["target"]: r for r in table}
    bad = []
    known = {BUILDER_WRITES, *TOOL_KINDS, *CHECK_WORKER_KINDS}
    for target, info in justifications.items():
        r = by.get(target)
        if r is None:
            if len(table) >= len(justifications):
                bad.append(f"worker justification: `{target}` is not a row of the table")
        elif r["placement"] != WORKER:
            bad.append(f"worker justification: `{target}` is now {r['placement']}: remove the worker-only "
                       "justification instead of leaving a stale reason")
        if set(info) - {"kind", "covered_by"}:
            bad.append(f"worker justification: `{target}` has keys other than kind and covered_by")
    for r in table:
        if r["placement"] != WORKER:
            continue
        t = r["target"]
        info = justifications.get(t)
        if not info:
            bad.append(f"`{t}`: worker_only with no machine-readable justification (kind; covered_by where "
                       "the row is a covered strong check)")
            continue
        kind = info.get("kind")
        if kind not in known:
            bad.append(f"`{t}`: `{kind}` is not a worker-only justification kind")
            continue
        if kind not in WORKER_KIND_ROLE.get(r["role"], set()):
            bad.append(f"`{t}`: `{kind}` is not a justification a {r['role']} may carry")
            continue
        p = probed.get(t)
        if kind == COVERED_STRONG_CHECK:
            covered = info.get("covered_by")
            other = by.get(covered or "")
            if not covered or covered == t or other is None:
                bad.append(f"`{t}`: covered_strong_check needs covered_by naming another row of the table")
            elif other["role"] != CHECK:
                bad.append(f"`{t}`: covered_by `{covered}` is not a check")
            elif other["placement"] not in AGGREGATE_PLACEMENTS:
                bad.append(f"`{t}`: covered_by `{covered}` is itself outside the aggregate tiers, existing "
                           "gates and suite: the worker-only reason would cover nothing")
        if kind == AWAITING_CLOSED_EXPERIMENT:
            if r["wanted"] != CLOSED:
                bad.append(f"`{t}`: awaiting_closed_experiment must name `{CLOSED}` as the tier it wants")
            if not p or "not_run" in p:
                bad.append(f"`{t}`: awaiting_closed_experiment has no probe row of the bytes it has now")
            elif not p["opens_results_ci"]:
                bad.append(f"`{t}`: awaiting_closed_experiment, but its probe opened nothing under "
                           f"{CI_DIR}/: correct the kind or move it toward the receipt tier")
            if any(v == "holds_at_both" for v, _ in flips.get(t, [])):
                bad.append(f"`{t}`: an experiment saw it hold at a receipt commit and at the closed head, "
                           f"and it wants {CLOSED}: move it into that tier")
        if kind == RECEIPT_BLOCKED_BY_RESULTS_CI:
            if r["wanted"] != RECEIPT:
                bad.append(f"`{t}`: receipt_blocked_by_results_ci must name `{RECEIPT}` as the tier it wants")
            if p and "not_run" not in p and not p["opens_results_ci"]:
                bad.append(f"`{t}`: receipt_blocked_by_results_ci, but its probe opened nothing under "
                           f"{CI_DIR}/: the existing promotion rule applies")
    return bad


# ------------------------------------------------------------------ the static gate
def wiring_problems(root: Path = ROOT) -> list[str]:
    bad = []
    f = root / CI_VALIDATE
    text = f.read_text() if f.is_file() else ""
    m = re.search(r"^EXTENDED = \[(.*?)^\]", text, re.MULTILINE | re.DOTALL)
    step = f'("{STEP[0]}", {json.dumps(STEP[1])}, [])'
    if not m or step not in m.group(1):
        bad.append(f"{CI_VALIDATE}: EXTENDED does not hold {step}: no receipt would name the receipt tier")
    f = root / RUNBOOK
    text = f.read_text() if f.is_file() else ""
    m = re.search(r"^VERIFY = \((.*?)^\s*$", text, re.MULTILINE | re.DOTALL)
    body = re.sub(r"#.*", "", m.group(1)) if m else ""
    gates = [json.loads(g) for g in re.findall(r"\[[^\[\]]*\]", body)]
    if GATE not in gates:
        bad.append(f"{RUNBOOK}: VERIFY does not hold {json.dumps(GATE)}: `make closure-verify` would pass a "
                   "head on which a closed-head member fails")
    else:
        for later in SUITE_GATES:
            if later in gates and gates.index(GATE) > gates.index(later):
                bad.append(f"{RUNBOOK}: VERIFY runs {json.dumps(GATE)} after {json.dumps(later)}: the gates that "
                           "run no test are judged before the ones that run the suite, and `slot-tier` is last")
    targets = SG.make_targets(root)
    for tier, t in TIER_TARGET.items():
        want = f"uv run python scripts/lane_check_tier.py run --tier {'receipt' if tier == RECEIPT else 'closed'}"
        if [ln.lstrip("@") for ln in targets.get(t, [""])[1:]] != [want]:
            bad.append(f"Makefile: `{t}` is not the one line `{want}`")
    return bad


def check_problems(root: Path = ROOT, table: list[dict] = TABLE, wiring: bool = True,
                   tier_of_d167=None, justifications: dict | None = None) -> list[str]:
    bad = []
    targets = SG.make_targets(root)
    names = [r["target"] for r in table]
    by = {r["target"]: r for r in table}
    if len(set(names)) != len(names):
        bad.append("the table names a target twice")
    # 1. every target added after BASE has a row, and every row is a target
    base = load_json(BASE_TARGETS, root)
    if not base or base.get("schema") != SCHEMA_BASE or base.get("base") != BASE:
        bad.append(f"{BASE_TARGETS} is missing or is not the list of {BASE[:12]}")
        at_base = set()
    else:
        at_base = set(base["targets"])
        from_git = base_targets_from_git(root)
        if from_git is not None and from_git != base["targets"]:
            bad.append(f"{BASE_TARGETS} is not the target list of the Makefile at {BASE[:12]}")
    for t in sorted(targets):
        if t not in at_base and t not in by and t not in OWN_TARGETS:
            bad.append(f"Makefile: `{t}` was added after {BASE[:12]} and has no row in TABLE of "
                       "scripts/lane_check_tier.py: say where it runs (a tier, the suite, or worker only and why)")
    for t in names:
        if t not in targets:
            bad.append(f"TABLE: `{t}` is not a target of the Makefile")
        elif t in at_base:
            bad.append(f"TABLE: `{t}` was a target at {BASE[:12]}: not a new target")
    # 2. what a row may say
    probe_rec = load_json(PROBE, root) or {}
    probed = {p["target"]: p for p in probe_rec.get("targets", [])}
    flips, _superseded_flips = experiment_verdicts(root)
    for r in table:
        t, place = r["target"], r["placement"]
        if place not in (RECEIPT, CLOSED, EXISTING, SUITE, WORKER):
            bad.append(f"`{t}`: `{place}` is not a placement")
            continue
        if not r["why"].strip():
            bad.append(f"`{t}`: no reason typed")
        in_tier = place in (RECEIPT, CLOSED)
        if in_tier and r["role"] not in (CHECK, OWNER_GATE):
            bad.append(f"`{t}`: a {r['role']} is not run by a tier (it writes, or needs an argument or a machine)")
        if r["role"] == OWNER_GATE and not r["expect_exit"]:
            bad.append(f"`{t}`: a gate shut by design is expected to exit non-zero, and the code is typed")
        if in_tier and (t in OWN_TARGETS or t in ("validate", "test", "closure-verify", "slot-tier")):
            bad.append(f"`{t}`: a tier does not run itself or the gate it is a step of")
        if in_tier or r["wanted"]:
            cmds, why = recipe(t, targets)
            p = probed.get(t)
            if why and t in targets:
                bad.append(f"`{t}`: {why}; a tier member is a leaf whose recipe is run as written")
            elif not p or "not_run" in p:
                bad.append(f"`{t}`: no probe row in {PROBE}: run `make lane-check-tier-probe`")
            else:
                stale = [prog for prog, b in p["program_blobs"].items() if blob_of(prog, root) != b]
                stale += [c[0] for c in cmds if c[0] not in p["program_blobs"]]
                if stale or p["commands"] != [" ".join(c) for c in cmds]:
                    bad.append(f"`{t}`: the probe row is of other bytes of {', '.join(sorted(set(stale))) or 'its recipe'}"
                               ": run `make lane-check-tier-probe` (the placement rests on what the program opens)")
                else:
                    if place == RECEIPT and p["opens_results_ci"]:
                        bad.append(f"`{t}`: in the receipt tier, and its probe opened {len(p['opened_under_results_ci'])} "
                                   f"file(s) under {CI_DIR}/ (first: {p['opened_under_results_ci'][0]}): a receipt "
                                   "does not hash that directory, so the step would be read as covering a head "
                                   "it did not run on")
                    if in_tier and p["exit_code"] != r["expect_exit"]:
                        bad.append(f"`{t}`: the probe saw exit {p['exit_code']}, the table expects {r['expect_exit']}")
                    if r["wanted"] == RECEIPT and not in_tier and not p["opens_results_ci"]:
                        bad.append(f"`{t}`: its probe opens nothing under {CI_DIR}/ and the table still leaves it "
                                   f"outside the receipt tier it wants: move it (placement {RECEIPT})")
        if in_tier:
            seen = flips.get(t, [])
            moved = [name for v, name in seen if v == "flips_to_fail"]
            if moved:
                bad.append(f"`{t}`: in a tier, and {moved[0]} saw it hold at the receipt commit and fail at the "
                           "closed head: its committed record is moved by the closing writes, and a gate on it "
                           "would ask for a walk that stales it again")
            if place == CLOSED and not any(v == "holds_at_both" for v, _ in seen):
                bad.append(f"`{t}`: in the closed-head tier, and no experiment record saw it hold at a receipt "
                           "commit and at the closed head of the same wave")
        if place == SUITE:
            file, _, func = (r["test"] or "").partition("::")
            f = root / file
            if not file or not f.is_file() or not re.search(rf"^def {re.escape(func)}\(", f.read_text(), re.MULTILINE):
                bad.append(f"`{t}`: placed in the suite, and `{r['test']}` is not a test function of the tree")
            else:
                p = probed.get(t)
                if not p or "not_run" in p:
                    bad.append(f"`{t}`: no probe row in {PROBE}: run `make lane-check-tier-probe`")
                elif p["opens_results_ci"]:
                    tier = tier_of_d167(root) if tier_of_d167 else SG.tier(root)
                    if file not in tier:
                        bad.append(f"`{t}`: its program opens {CI_DIR}/ and {file} is not in the tier of D167: "
                                   "nothing runs the check at the closed head")
    bad += worker_coverage_problems(table, probed, flips, justifications=justifications)
    if wiring:
        bad += wiring_problems(root)
        doc = root / DOC
        if not doc.is_file() or doc.read_text() != render(root, table):
            bad.append(f"{DOC} is not the rendering of the table and the records: run `make lane-check-tier-build`")
        if load_json(COVERAGE, root) != coverage(root, table):
            bad.append(f"{COVERAGE} is not the coverage reading of the table: run `make lane-check-tier-build`")
    return bad


# ------------------------------------------------------------------ the run
def make_runner(cmd: list[str], root: Path) -> int:
    return subprocess.run(["uv", "run", "python", *cmd], cwd=root, check=False, timeout=MEMBER_TIMEOUT).returncode


def run(tier: str, root: Path = ROOT, table: list[dict] = TABLE, runner=make_runner, out=print,
        problems=None) -> int:
    """The members of one tier, in the order of the table, each to its end."""
    place = TIERS[tier]
    if out is print:        # a member writes to the same stream: keep the lines in the order they happened
        out = functools.partial(print, flush=True)
    bad = check_problems(root, table) if problems is None else problems
    if bad:
        out(f"lane check tier ({DECISION}): refused: the table does not hold, no member was run:")
        for b in bad:
            out(f"  - {b}")
        return REFUSED
    targets = SG.make_targets(root)
    failed = []
    for r in members(place, table):
        cmds, _ = recipe(r["target"], targets)
        rc = 0
        for cmd in cmds:
            rc = runner(cmd, root)
            if rc != 0:
                break
        ok = rc == r["expect_exit"]
        shut = " (shut by design)" if r["role"] == OWNER_GATE else ""
        out(f"lane check tier: {'ok    ' if ok else 'FAILED'} `make {r['target']}` exit {rc}, expected "
            f"{r['expect_exit']}{shut}")
        if not ok:
            failed.append(r["target"])
    n = len(members(place, table))
    head = git("rev-parse", "HEAD", cwd=root)[:12] or "no commit"
    if failed:
        out(f"lane check tier: {tier}: RED at {head}: {len(failed)} of {n} members: {', '.join(failed)}")
        return FAILED
    out(f"lane check tier: {tier}: {n} of {n} members as expected at {head}; the members left to the suite or "
        "to a worker are listed by `make lane-check-tier-plan`")
    return OK


# ------------------------------------------------------------------ rendering
def render(root: Path = ROOT, table: list[dict] = TABLE) -> str:
    probe_rec = load_json(PROBE, root) or {}
    probed = {p["target"]: p for p in probe_rec.get("targets", [])}
    exps = experiments(root)
    current_verdicts, superseded_verdicts = experiment_verdicts(root)
    cov = coverage(root, table)
    worker_cov = cov["worker_only"]
    L = [f"# Where the check targets added since the wave-12 head run ({DECISION}, post hoc)", "",
         (f"Generated by `scripts/lane_check_tier.py build` from the table in that script, `{PROBE}` and the "
         f"experiment records beside it. Do not edit; `make lane-check-tier-check` compares it."), "",
         ("A receipt is about the tracked tree without `results/ci/`, and the closing order ends with commits "
         "that change only that directory. So a check target runs in one of two places:"), "",
         (f"- **receipt tier** (`make {TIER_TARGET[RECEIPT]}`, step `{STEP[0]}` of the `extended` tier of "
         f"`{CI_VALIDATE}`): the program opened no file under `results/ci/` when probed."),
         (f"- **closed-head tier** (`make {TIER_TARGET[CLOSED]}`, a gate of `make closure-verify`): the program "
         "reads `results/ci/`, and an experiment saw it hold at the commit the receipts of a closed wave name "
         "and at that wave's closed head."), "",
         ("A check that fits neither is `worker_only`, with the tier it would join where there is one. The "
         "tiers run recipes, not each other: no member is an aggregate, and neither tier is a member of "
         "either."), "",
         f"## Aggregate coverage reading ({COVERAGE_DECISION})", "",
         (f"- `{cov['aggregate_or_suite_targets']}` of `{cov['targets']}` rows are in the receipt tier, the "
          "closed-head tier, an existing gate or the suite. The rest are not a pile of unaggregated checks: "
          f"`{worker_cov['non_checks']}` of `{worker_cov['total']}` worker-only rows are builders or tools, "
          f"and `{worker_cov['checks']}` are checks."),
         "- Worker-only rows by machine-checked justification: "
         + ", ".join(f"`{k}` {n}" for k, n in worker_cov["by_kind"].items()) + ".",
         ("- A `covered_strong_check` stays runnable by hand and names the aggregate check covering the same "
          "artifact; an `awaiting_closed_experiment` row names the closed-head tier and is refused once an "
          "experiment saw it hold at both commits; `receipt_blocked_by_results_ci` is permitted only while "
          "the probe still opens the closing layer."),
         ("- Recursion and ordering are controlled rather than asserted: tiers run leaf recipes in table order, "
          "never themselves, and never stop at the first failure; the closed-head tier is wired before the "
          "suite gates. The controls below cover those rules, worker-only promotion, sharded experiments and "
          "superseded entry-program bytes."),
         "- Worker-only checks: "
         + "; ".join(f"`{r['target']}` ({r['kind']}"
                     + (f", covered by `{r['covered_by']}`" if r.get("covered_by") else "")
                     + (f", wants `{r['wanted']}`" if r.get("wanted") else "") + ")"
                     for r in worker_cov["check_rows"]) + ".",
         "",
         ("| target | entry | role | where it runs | expected exit | opened under `results/ci/` (probe) | "
         "receipt commit → closed head (experiment) | worker justification | why |"),
         "|---|---|---|---|---|---|---|---|---|"]
    for r in table:
        p = probed.get(r["target"])
        opened = "not probed" if not p or "not_run" in p else (
            "nothing" if not p["opens_results_ci"] else
            ", ".join(f"{n} {k}" for k, n in p["opened_by_kind"].items()))
        seen = [v for v, _ in current_verdicts.get(r["target"], [])]
        stale = [v for v, _ in superseded_verdicts.get(r["target"], [])]
        if stale:
            seen += [f"{v} (superseded program bytes)" for v in stale]
        where = r["placement"] + (f" (wants {r['wanted']})" if r["wanted"] else "")
        if r["placement"] == SUITE:
            where += f": `{r['test']}`"
        info = WORKER_JUSTIFICATIONS.get(r["target"], {}) if r["placement"] == WORKER else {}
        justification = info.get("kind", "")
        if info.get("covered_by"):
            justification += f"; covered by `{info['covered_by']}`"
        L.append(f"| `{r['target']}` | {r['decision']} | {r['role']} | {where} | "
                 f"{'' if r['expect_exit'] is None else r['expect_exit']} | {opened} | "
                 f"{', '.join(seen) or 'not run'} | {justification} | {r['why']} |")
    L += ["", "## The records", ""]
    L.append(f"- `{COVERAGE}`: the machine-readable form of the coverage reading above "
             f"(`{worker_cov['checks']}` worker-only checks, `{worker_cov['non_checks']}` worker-only "
             "builders/tools).")
    if probe_rec:
        L.append(f"- `{PROBE}`: probed at `{(probe_rec.get('commit') or '')[:12]}`; "
                 f"{sum(1 for p in probed.values() if p.get('opens_results_ci'))} of {len(probed)} programs opened "
                 "a file under `results/ci/`.")
    for e in exps:
        n = {v: sum(1 for t in e["targets"] if t["verdict"] == v) for v in sorted({t["verdict"] for t in e["targets"]})}
        shards = f"; merged from {len(e['merged_from_runs'])} selected runs" if e.get("merged_from_runs") else ""
        L.append(f"- `{OUT_DIR}/{experiment_name(e)}`: receipt commit `{e['receipt_commit'][:12]}`, closed head "
                 f"`{e['closed_head'][:12]}`, same contents outside `results/ci/`: "
                 f"{'yes' if e['same_contents_outside_results_ci'] else 'no'}{shards}; "
                 + ", ".join(f"{k} {v}" for k, v in n.items()) + ". Flipped to fail: "
                 + (", ".join(f"`{t['target']}`" for t in e["targets"] if t["verdict"] == "flips_to_fail") or "none")
                 + ".")
    L += ["", "## What the gate holds (`make lane-check-tier-check`, also in the suite)", ""]
    L += [f"- {s}" for s in RULES]
    L += ["", "## Negative controls (`make lane-check-tier-controls`)", ""]
    L += [f"- `{name}`: {what}" for name, what, _ in CONTROLS]
    L += ["", "## Limits", "",
          "- A reader that is not a Python process is not seen by the probe.",
          "- The probe is held to the bytes of the entry program of a recipe, not of the modules it imports.",
          "- The experiment is one closed wave, with the programs as its two commits had them.",
          ("- A merged experiment record is shards of that same commit pair, not one invocation; the record "
           "names each shard's selected targets."),
          ("- Whether an experiment row is about current bytes is decided from the recipe and entry-program "
           "blobs only; imported modules can change without changing that comparison."),
          "- A `suite` row names a test; that the test is the same check as the target is read by a person.",
          ("- A target added by a later lane fails the gate until it has a row. That is the point of the gate "
          "and a cost to every integration."), ""]
    return "\n".join(L)


RULES = [
    "every make target added after the base commit has a row, and every row is such a target",
    ("a tier member is a check or a gate shut by design, a leaf whose recipe is `uv run python <program>`, "
    "and never a tier, `validate`, `test`, `closure-verify` or `slot-tier`"),
    "a tier member, and a row that names the tier it wants, has a probe row of the bytes its entry program has now",
    "a member of the receipt tier opened nothing under `results/ci/`",
    ("no tier member flipped to fail in an experiment of the recipe and entry-program bytes this tree has; "
     "a member of the closed-head tier held at both commits of one such experiment"),
    "a row that wants the receipt tier and opens nothing under `results/ci/` is not left outside it",
    ("every worker-only row carries one machine-readable justification of a closed enumeration, consistent "
     "with its role; a builder writes artifacts and a tool's argument, host, network, clone-state or "
     "convenience reason is explicit"),
    ("a covered strong check names another check in the receipt tier, closed-head tier, an existing gate or "
     "the suite; a worker-only check waiting for the closed-head experiment reads `results/ci/`, names that "
     "tier, and is refused once the experiment saw it hold"),
    "the generated coverage artifact and document are the table's current reading, not typed prose",
    "a `suite` row names a test function of the tree, in the tier of D167 when the program opens `results/ci/`",
    ("the receipt tier is a step of `extended`; the closed-head tier is a gate of `closure-verify`, before the "
    "gates that run the suite"),
    "a gate shut by design has a typed non-zero expected exit, and the run fails when it exits anything else",
]


# ------------------------------------------------------------------ negative controls
def _scratch(tmp: Path, programs: dict[str, str], table: list[dict], probe_rows: dict | None = None,
             experiment_rows: dict | None = None, base: list[str] = ("old-check",)) -> Path:
    """A scratch tree: a Makefile with one leaf per program, a table, the records."""
    root = tmp
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(exist_ok=True)
    mk = ["old-check:", "\t@uv run python scripts/old.py", ""]
    for name, body in programs.items():
        (root / "scripts" / f"{name}.py").write_text(body)
        mk += [f"{name}:  ## a leaf", f"\t@uv run python scripts/{name}.py", ""]
    (root / "Makefile").write_text("\n".join(mk))
    (root / BASE_TARGETS).write_text(dumps({"schema": SCHEMA_BASE, "base": BASE, "targets": sorted(base)}))
    rows = []
    for r in table:
        if r["role"] not in (CHECK, OWNER_GATE) or r["target"] not in programs:
            continue
        prog = f"scripts/{r['target']}.py"
        extra = (probe_rows or {}).get(r["target"], {})
        opened = extra.get("opened", [])
        rows.append({"target": r["target"], "commands": [prog],
                     "program_blobs": {prog: extra.get("blob", blob_of(prog, root))},
                     "exit_code": extra.get("exit_code", r["expect_exit"]), "opened_under_results_ci": opened,
                     "opened_by_kind": {"generated_top_level": len(opened)} if opened else {},
                     "opens_results_ci": bool(opened)})
    (root / PROBE).write_text(dumps({"schema": SCHEMA_PROBE, "commit": None, "targets": rows}))
    if experiment_rows is not None:
        (root / OUT_DIR / f"experiment_{'a' * 12}_{'b' * 12}.json").write_text(dumps({
            "schema": SCHEMA_EXPERIMENT, "receipt_commit": "a" * 40, "closed_head": "b" * 40,
            "same_contents_outside_results_ci": True,
            "targets": [{"target": t, "verdict": v} for t, v in experiment_rows.items()]}))
    return root


def _py_runner(calls: list[str]):
    def runner(cmd, root):
        calls.append(cmd[0])
        return subprocess.run([sys.executable, *cmd], cwd=root, capture_output=True, check=False).returncode
    return runner


EXIT0, EXIT1, EXIT2 = "raise SystemExit(0)\n", "raise SystemExit(1)\n", "raise SystemExit(2)\n"


def _static(root, table, justifications=None):
    return check_problems(root, table, wiring=False, tier_of_d167=lambda r: set(), justifications=justifications)


def c_order(tmp):
    t = [row(n, "D0", CHECK, RECEIPT, "x") for n in ("b-check", "a-check", "c-check")]
    root = _scratch(tmp, {n: EXIT0 for n in ("a-check", "b-check", "c-check")}, t)
    calls, said = [], []
    rc = run("receipt", root, t, _py_runner(calls), said.append, problems=_static(root, t))
    return rc == OK and calls == ["scripts/b-check.py", "scripts/a-check.py", "scripts/c-check.py"]


def c_no_early_stop(tmp):
    t = [row(n, "D0", CHECK, RECEIPT, "x") for n in ("a-check", "b-check", "c-check")]
    root = _scratch(tmp, {"a-check": EXIT1, "b-check": EXIT0, "c-check": EXIT1}, t,
                    probe_rows={"a-check": {"exit_code": 0}, "c-check": {"exit_code": 0}})
    calls, said = [], []
    rc = run("receipt", root, t, _py_runner(calls), said.append, problems=_static(root, t))
    return (rc == FAILED and len(calls) == 3 and "RED" in said[-1] and "a-check, c-check" in said[-1]
            and sum("FAILED" in s for s in said) == 2)


def c_shut_gate_opens(tmp):
    t = [row("owner-gate", "D0", OWNER_GATE, RECEIPT, "x", expect=2)]
    shut = _scratch(tmp / "shut", {"owner-gate": EXIT2}, t)
    opened = _scratch(tmp / "open", {"owner-gate": EXIT0}, t, probe_rows={"owner-gate": {"exit_code": 2}})
    said = []
    a = run("receipt", shut, t, _py_runner([]), said.append, problems=_static(shut, t))
    b = run("receipt", opened, t, _py_runner([]), said.append, problems=_static(opened, t))
    untyped = [row("owner-gate", "D0", OWNER_GATE, RECEIPT, "x", expect=0)]
    return a == OK and b == FAILED and any("expected to exit non-zero" in p for p in _static(shut, untyped))


def c_receipt_member_reads_slot(tmp):
    t = [row("a-check", "D0", CHECK, RECEIPT, "x")]
    root = _scratch(tmp, {"a-check": EXIT0}, t, probe_rows={"a-check": {"opened": ["results/ci/W99_CLOSING.md"]}})
    bad = _static(root, t)
    calls, said = [], []
    rc = run("receipt", root, t, _py_runner(calls), said.append, problems=bad)
    return any("a receipt does not hash that directory" in b for b in bad) and rc == REFUSED and not calls


def c_closure_dependent_member(tmp):
    t = [row("a-check", "D0", CHECK, CLOSED, "x")]
    flip = _scratch(tmp / "flip", {"a-check": EXIT0}, t, experiment_rows={"a-check": "flips_to_fail"})
    none = _scratch(tmp / "none", {"a-check": EXIT0}, t)
    held = _scratch(tmp / "held", {"a-check": EXIT0}, t, experiment_rows={"a-check": "holds_at_both"})
    return (any("moved by the closing writes" in b for b in _static(flip, t))
            and any("no experiment record" in b for b in _static(none, t)) and _static(held, t) == [])


def c_unclassified_target(tmp):
    t = [row("a-check", "D0", CHECK, RECEIPT, "x")]
    root = _scratch(tmp, {"a-check": EXIT0, "new-check": EXIT0}, t)
    bad = _static(root, t)
    ghost = t + [row("gone-check", "D0", CHECK, WORKER, "x"), row("old-check", "D0", CHECK, WORKER, "x")]
    bad2 = _static(_scratch(tmp / "g", {"a-check": EXIT0}, ghost), ghost)
    return (any("`new-check` was added after" in b for b in bad) and any("`gone-check` is not a target" in b for b in bad2)
            and any("`old-check` was a target at" in b for b in bad2))


def c_program_changed_after_probe(tmp):
    t = [row("a-check", "D0", CHECK, RECEIPT, "x")]
    root = _scratch(tmp, {"a-check": EXIT0}, t)
    before = _static(root, t)
    (root / "scripts/a-check.py").write_text("open('results/ci/x')\n")
    return before == [] and any("the probe row is of other bytes" in b for b in _static(root, t))


def c_aggregate_or_self_member(tmp):
    t = [row("agg-check", "D0", CHECK, RECEIPT, "x"), row("build-it", "D0", BUILDER, RECEIPT, "x"),
         row("lane-check-tier", "D0", CHECK, CLOSED, "x")]
    root = _scratch(tmp, {"agg-check": EXIT0, "build-it": EXIT0}, t)
    mk = (root / "Makefile").read_text().replace("agg-check:  ## a leaf", "agg-check: old-check  ## not a leaf")
    (root / "Makefile").write_text(mk + "lane-check-tier:\n\t@uv run python scripts/lane_check_tier.py run --tier receipt\n")
    bad = _static(root, t)
    return (any("an aggregate, not a leaf" in b for b in bad) and any("a builder is not run by a tier" in b for b in bad)
            and any("does not run itself" in b for b in bad))


def c_wanted_row_left_outside(tmp):
    name = "closing-reader-check"
    t = [row(name, "D0", CHECK, WORKER, "x", wanted=RECEIPT)]
    just = {name: {"kind": RECEIPT_BLOCKED_BY_RESULTS_CI}}
    reads = _scratch(tmp / "reads", {name: EXIT0}, t, probe_rows={name: {"opened": ["results/ci/W99_CLOSING.md"]}})
    free = _scratch(tmp / "free", {name: EXIT0}, t)
    return (_static(reads, t, just) == []
            and any("still leaves it outside" in b for b in _static(free, t, just)))


def c_worker_reason_closed_enum(tmp):
    builder = row("build-it", "D0", BUILDER, WORKER, "x")
    check = row("a-check", "D0", CHECK, WORKER, "x")
    missing = worker_coverage_problems([builder], justifications={})
    wrong_role = worker_coverage_problems([builder], justifications={"build-it": {"kind": COVERED_STRONG_CHECK}})
    unknown = worker_coverage_problems([check], justifications={"a-check": {"kind": "because"}})
    good = worker_coverage_problems([builder], justifications={"build-it": {"kind": BUILDER_WRITES}})
    stale = worker_coverage_problems([dict(builder, placement=RECEIPT)],
                                     justifications={"build-it": {"kind": BUILDER_WRITES}})
    return (any("no machine-readable justification" in b for b in missing)
            and any("not a justification a builder" in b for b in wrong_role)
            and any("not a worker-only justification kind" in b for b in unknown)
            and good == [] and any("remove the worker-only justification" in b for b in stale))


def c_covered_strong_cover_must_aggregate(tmp):
    strong = row("strong-check", "D0", CHECK, WORKER, "x")
    cover_worker = row("cover-check", "D0", CHECK, WORKER, "x")
    cover_receipt = dict(cover_worker, placement=RECEIPT)
    just = {"strong-check": {"kind": COVERED_STRONG_CHECK, "covered_by": "cover-check"},
            "cover-check": {"kind": COVERED_STRONG_CHECK, "covered_by": "cover-check"}}
    bad = worker_coverage_problems([strong, cover_worker], justifications=just)
    good = worker_coverage_problems([strong, cover_receipt],
                                    justifications={"strong-check": just["strong-check"]})
    self_cover = worker_coverage_problems([strong], justifications={
        "strong-check": {"kind": COVERED_STRONG_CHECK, "covered_by": "strong-check"}})
    return (any("cover nothing" in b for b in bad) and good == []
            and any("naming another row" in b for b in self_cover))


def c_closed_experiment_promotion(tmp):
    audit = row("audit-check", "D0", CHECK, WORKER, "x", wanted=CLOSED)
    just = {"audit-check": {"kind": AWAITING_CLOSED_EXPERIMENT}}
    opened = {"audit-check": {"opens_results_ci": True}}
    free = {"audit-check": {"opens_results_ci": False}}
    waiting = worker_coverage_problems([audit], opened, {}, just)
    promoted = worker_coverage_problems([audit], opened, {"audit-check": [("holds_at_both", "experiment_x")]}, just)
    wrong_kind = worker_coverage_problems([audit], free, {}, just)
    return (waiting == [] and any("move it into that tier" in b for b in promoted)
            and any("opened nothing" in b for b in wrong_kind))


def c_experiment_merge_shards(tmp):
    base = {"schema": SCHEMA_EXPERIMENT, "receipt_commit": "a" * 40, "closed_head": "b" * 40,
            "closed_head_descends_from_receipt_commit": True,
            "content_tree_sha256": {"receipt_commit": "x", "closed_head": "x"},
            "same_contents_outside_results_ci": True, "paths_changed_between": [], "limits": []}
    old = {**base, "targets": [{"target": "a-check", "verdict": "holds_at_both"},
                               {"target": "b-check", "verdict": "holds_at_both"}],
           "targets_selected": ["a-check", "b-check"]}
    new = {**base, "targets": [{"target": "c-check", "verdict": "holds_at_both"}],
           "targets_selected": ["c-check"]}
    merged = merge_experiment_records(old, new)
    replacement = {**base, "targets": [{"target": "a-check", "verdict": "flips_to_fail"}],
                   "targets_selected": ["a-check"]}
    again = merge_experiment_records(merged, replacement)
    mismatched = dict(new, closed_head="c" * 40)
    try:
        merge_experiment_records(old, mismatched)
        refused = False
    except ValueError:
        refused = True
    return ([t["target"] for t in merged["targets"]] == ["a-check", "b-check", "c-check"]
            and merged["targets_selected"] == ["a-check", "b-check", "c-check"]
            and len(merged["merged_from_runs"]) == 2 and len(again["merged_from_runs"]) == 3
            and [t["target"] for t in again["targets"]].count("a-check") == 1
            and next(t for t in again["targets"] if t["target"] == "a-check")["verdict"] == "flips_to_fail"
            and refused)


def c_superseded_experiment_bytes(tmp):
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True, capture_output=True)
    (tmp / "scripts").mkdir()
    (tmp / "Makefile").write_text("a-check:\n\t@uv run python scripts/a-check.py\n")
    original = "raise SystemExit(0)\n"
    (tmp / "scripts/a-check.py").write_text(original)
    subprocess.run(["git", "add", "Makefile", "scripts/a-check.py"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=control", "-c", "user.email=control",
                    "commit", "-q", "-m", "control"], cwd=tmp, check=True, capture_output=True)
    old = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp, check=True, capture_output=True,
                         text=True).stdout.strip()
    e = {"receipt_commit": old, "targets": [{"target": "a-check", "verdict": "flips_to_fail"}]}
    same = experiment_applicability(e, tmp)["a-check"]
    (tmp / "scripts/a-check.py").write_text("raise SystemExit(1)\n")
    changed = experiment_applicability(e, tmp)["a-check"]
    return same is True and changed is False


def c_wiring(tmp):
    (tmp / "scripts").mkdir(parents=True)
    (tmp / CI_DIR).mkdir(parents=True)
    step = f'    ("{STEP[0]}", {json.dumps(STEP[1])}, []),\n'
    tier = lambda *g: "VERIFY = (" + ",\n          ".join(json.dumps(list(x)) for x in g) + ")\n\n\ndef verify():\n    pass\n"
    mk = "".join(f"{t}:\n\t@uv run python scripts/lane_check_tier.py run --tier {k}\n\n"
                 for k, t in (("receipt", TIER_TARGET[RECEIPT]), ("closed", TIER_TARGET[CLOSED])))
    seen = []
    for ext, ver, makefile in (
            ("EXTENDED = [\n" + step + "]\n", tier(GATE, *SUITE_GATES), mk),                 # holds
            ("EXTENDED = [\n]\n", tier(GATE, *SUITE_GATES), mk),                             # no step
            ("EXTENDED = [\n" + step + "]\n", tier(*SUITE_GATES), mk),                       # no gate
            ("EXTENDED = [\n" + step + "]\n", tier(SUITE_GATES[0], GATE, SUITE_GATES[1]), mk),   # after the suite gate
            ("EXTENDED = [\n" + step + "]\n", tier(*SUITE_GATES, GATE), mk),                 # after slot-tier
            ("EXTENDED = [\n" + step + "]\n", tier(GATE, *SUITE_GATES), mk.replace("--tier closed", "--tier closed || true"))):
        (tmp / CI_VALIDATE).write_text(ext)
        (tmp / RUNBOOK).write_text(ver)
        (tmp / "Makefile").write_text(makefile)
        seen.append(wiring_problems(tmp))
    return (seen[0] == [] and any("EXTENDED does not hold" in b for b in seen[1])
            and any("VERIFY does not hold" in b for b in seen[2]) and any("after" in b for b in seen[3])
            and any("after" in b for b in seen[4]) and any("is not the one line" in b for b in seen[5]))


def c_probe_sees_an_open(tmp):
    (tmp / CI_DIR).mkdir(parents=True)
    (tmp / "scripts").mkdir()
    (tmp / "src").mkdir()
    (tmp / CI_DIR / "W99_CLOSING.md").write_text("x\n")
    (tmp / "other.md").write_text("x\n")
    (tmp / "scripts/reads.py").write_text(
        "import subprocess, sys\nsubprocess.run([sys.executable, '-c', \"open('results/ci/W99_CLOSING.md').read()\"], check=True)\n")
    (tmp / "scripts/does_not.py").write_text("open('other.md').read()\n")
    with tempfile.TemporaryDirectory(prefix="lane-check-tier-") as t:
        a = probe_one([["scripts/reads.py"]], tmp, sys.executable, Path(t), "a")
        b = probe_one([["scripts/does_not.py"]], tmp, sys.executable, Path(t), "b")
    return a == (0, ["results/ci/W99_CLOSING.md"]) and b == (0, [])


CONTROLS = [
    ("order", "members run in the order of the table, not of their names", c_order),
    ("no_early_stop", "a failing member does not stop the ones after it, and the run is red with both named",
     c_no_early_stop),
    ("shut_gate_opens", ("a gate shut by design that exits 0 fails the run; one typed with expected exit 0 is "
     "refused"), c_shut_gate_opens),
    ("receipt_member_reads_slot", ("a receipt-tier member whose probe opened a file under results/ci/ is refused "
     "and the run starts no member"), c_receipt_member_reads_slot),
    ("closure_dependent_member", ("a closed-head member that an experiment saw flip to fail is refused, and so is "
     "one no experiment saw hold"), c_closure_dependent_member),
    ("unclassified_target", ("a target added after the base with no row is refused; so is a row that is no "
     "target, or was one at the base"), c_unclassified_target),
    ("program_changed_after_probe", ("a member whose entry program changed after the probe is refused until "
     "probed again"), c_program_changed_after_probe),
    ("aggregate_or_self_member", "an aggregate, a builder and the tier itself are refused as members",
     c_aggregate_or_self_member),
    ("wanted_row_left_outside", ("a row that wants the receipt tier is refused outside it once its probe opens "
     "nothing under results/ci/, and accepted outside it while it does"), c_wanted_row_left_outside),
    ("worker_reason_closed_enum", ("a worker-only row with no machine-readable reason, an unknown kind, a kind "
     "its role may not carry, or a stale reason after promotion is refused"), c_worker_reason_closed_enum),
    ("covered_strong_cover_must_aggregate", ("a covered strong check whose covering row is itself outside every "
     "aggregate placement, or whose cover is itself, is refused"), c_covered_strong_cover_must_aggregate),
    ("closed_experiment_promotion", ("a worker-only check waiting for the closed-head experiment is accepted "
     "while the evidence is absent, refused when its probe opens nothing under results/ci/, and refused once "
     "an experiment saw it hold at both commits"), c_closed_experiment_promotion),
    ("experiment_merge_shards", ("shards of one commit-pair experiment merge in target order without duplication, "
     "a repeated target is replaced rather than doubled, and a shard of another closed head is refused"),
     c_experiment_merge_shards),
    ("superseded_experiment_bytes", ("an experiment row is applicable to the same entry-program bytes and is "
     "superseded once those bytes differ"), c_superseded_experiment_bytes),
    ("wiring", ("the step missing from the extended tier, the gate missing from closure-verify or placed after a "
     "gate that runs the suite, and a recipe that hides the exit code are each refused"), c_wiring),
    ("probe_sees_an_open", ("the probe lists a file under results/ci/ opened by a child Python process and lists "
     "nothing for a program that opens none"), c_probe_sees_an_open),
]


def controls(out=print) -> int:
    failed = []
    for name, what, fn in CONTROLS:
        with tempfile.TemporaryDirectory(prefix="lane-check-tier-") as tmp:
            ok = bool(fn(Path(tmp)))
        out(f"lane check tier: control {name}: {'as expected' if ok else 'NOT AS EXPECTED'}: {what}")
        if not ok:
            failed.append(name)
    out(f"lane check tier: {len(CONTROLS) - len(failed)} of {len(CONTROLS)} controls as expected")
    return FAILED if failed else OK


# ------------------------------------------------------------------ commands
def plan(root: Path = ROOT, table: list[dict] = TABLE, out=print) -> int:
    for place in (RECEIPT, CLOSED, EXISTING, SUITE, WORKER):
        rows = members(place, table)
        tier = f" (make {TIER_TARGET[place]})" if place in TIER_TARGET else ""
        out(f"{place}{tier}: {len(rows)}")
        for r in rows:
            exp = "" if r["expect_exit"] in (None, 0) else f" [expected exit {r['expect_exit']}]"
            want = f" [wants {r['wanted']}]" if r["wanted"] else ""
            info = WORKER_JUSTIFICATIONS.get(r["target"], {}) if r["placement"] == WORKER else {}
            kind = f" [{info['kind']}]" if info.get("kind") else ""
            out(f"  {r['target']} ({r['decision']}, {r['role']}){exp}{want}{kind}: {r['why']}")
    return OK


def build(root: Path = ROOT) -> int:
    from_git = base_targets_from_git(root)
    if from_git is None:
        print(f"lane check tier: {BASE[:12]} is not in this clone: the base list is left as it is")
    else:
        (root / OUT_DIR).mkdir(parents=True, exist_ok=True)
        (root / BASE_TARGETS).write_text(dumps({
            "schema": SCHEMA_BASE, "decision": DECISION, "base": BASE,
            "what": "the make targets of the Makefile at the base commit (git show <base>:Makefile); a target "
                    "that is not here was added after it",
            "targets": from_git}))
    (root / OUT_DIR).mkdir(parents=True, exist_ok=True)
    (root / COVERAGE).write_text(dumps(coverage(root)))
    (root / DOC).write_text(render(root))
    print(f"lane check tier: wrote {BASE_TARGETS if from_git is not None else '(no base list)'}, {COVERAGE} and {DOC}")
    return OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=("plan", "run", "probe", "experiment", "controls", "build"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tier", choices=sorted(TIERS))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", nargs="*", default=None, help="probe, experiment: these targets only (merged into the record)")
    ap.add_argument("--receipt-commit")
    ap.add_argument("--closed-head")
    ap.add_argument("--workdir", default=None, help="experiment: keep the scratch clones here")
    ap.add_argument("--merge", action="store_true",
                    help="experiment --write: merge this shard into an existing record of the same two commits")
    a = ap.parse_args(argv)
    if a.check:
        bad = check_problems()
        for b in bad:
            print(f"lane check tier: {b}")
        if not bad:
            print(f"lane check tier ({DECISION}): {len(TABLE)} targets added after {BASE[:12]} have a row: "
                  + ", ".join(f"{len(members(p))} {p}" for p in (RECEIPT, CLOSED, EXISTING, SUITE, WORKER))
                  + "; the tiers are wired and hold their rules; no member was run")
        return FAILED if bad else OK
    if a.cmd == "plan":
        return plan()
    if a.cmd == "run":
        if not a.tier:
            ap.error("run needs --tier")
        return run(a.tier)
    if a.cmd == "controls":
        return controls()
    if a.cmd == "build":
        return build()
    if a.cmd == "probe":
        rec = probe(only=a.only)
        if a.only and (old := load_json(PROBE)):
            new = {p["target"]: p for p in rec["targets"]}
            rec["targets"] = [new.pop(p["target"], p) for p in old["targets"]] + list(new.values())
            rec["rows_probed_at"] = {**old.get("rows_probed_at", {}), **{t: rec["commit"] for t in a.only}}
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            (ROOT / PROBE).write_text(dumps(rec))
            print(f"lane check tier: wrote {PROBE}; run `make lane-check-tier-build` for the document")
        return OK
    if a.cmd == "experiment":
        if not (a.receipt_commit and a.closed_head):
            ap.error("experiment needs --receipt-commit and --closed-head")
        rec = experiment(a.receipt_commit, a.closed_head, workdir=Path(a.workdir) if a.workdir else None, only=a.only)
        if a.write:
            (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
            out = ROOT / OUT_DIR / experiment_name(rec)
            if a.merge and out.is_file():
                try:
                    rec = merge_experiment_records(json.loads(out.read_text()), rec)
                except ValueError as e:
                    print(f"lane check tier: experiment merge refused: {e}")
                    return REFUSED
            out.write_text(dumps(rec))
            print(f"lane check tier: wrote {OUT_DIR}/{experiment_name(rec)}")
        else:
            print(dumps(rec))
        return OK
    ap.print_help()
    return REFUSED


if __name__ == "__main__":
    sys.exit(main())
