#!/usr/bin/env python3
"""One machine-checked execution dossier for the owner decisions left open.

POST HOC (docs/DECISIONS.md D241; dependency repair D244). This script decides
nothing. It writes no owner file, pushes no tag, uploads nothing, submits nothing,
adjudicates nothing, applies no patch and points no closure command anywhere else.
It reads the committed owner packages and records for the seven owner items named
by the wave-16 verifier and writes one consolidated dossier plus a scratch
fixed-point rehearsal of the dossier's dependency design:

    uv run python scripts/owner_decision_execution_dossier.py            # write artifacts
    uv run python scripts/owner_decision_execution_dossier.py --check    # byte check + guards
    uv run python scripts/owner_decision_execution_dossier.py verify     # committed-record check

The dossier is evidence organization, not authorization. Where a stable committed
package has an exact command, the dossier carries it as text. Commands generated in
closure-phase artifacts are references into those current artifacts, not copies.
Where execution is an owner action in a web interface, or no committed rollback
exists, the dossier says that explicitly rather than inventing a command. Stable
file hashes are computed at build time; closure/release artifacts are deliberately
not byte-pinned. No result figure is typed here.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/owner_decision_execution_dossier.py"
SCHEMA = "malha-owner-decision-execution-dossier/1"
LANE = "owner-decision-consolidated-execution-dossier"
DECISION = "D241"  # the original dossier lane; the integration may renumber it
DEPENDENCY_REPAIR_DECISION = "D244"  # post-hoc dependency/ordering repair; no owner decision
ORDER_HARDENING_DECISION = "D262"  # post-hoc residual hardening of that ordering; no owner decision
OUT_DIR = ROOT / "results" / "owner_decision_execution_dossier"
REPORT = OUT_DIR / "DOSSIER.json"
DOC = ROOT / "docs" / "OWNER_DECISION_EXECUTION_DOSSIER.md"
FIXEDPOINT = OUT_DIR / "FIXEDPOINT_REHEARSAL.json"
FIXEDPOINT_DOC = OUT_DIR / "FIXEDPOINT_REHEARSAL.md"
REPORT_REL = "results/owner_decision_execution_dossier/DOSSIER.json"
DOC_REL = "docs/OWNER_DECISION_EXECUTION_DOSSIER.md"
FIXEDPOINT_REL = "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.json"
FIXEDPOINT_DOC_REL = "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.md"
FIXEDPOINT_SCHEMA = "malha-owner-decision-dossier-fixedpoint/1"

PREREG_PACKET = "results/provenance/prereg_v3_owner_execution_packet.json"
PREREG_PACK = "results/provenance/prereg_v3_execution_pack.json"
HF_PLAN = "release/hf-v2.2/UPLOAD_PLAN.json"
HF_OFFLINE = "results/release/hf_offline_proof.json"
HF_CROSS_GZIP = "results/release/hf_cross_gzip.json"
HF_VIEWER = "results/release/hf_viewer_loadability.json"
ARXIV_MANIFEST = "paper/arxiv/MANIFEST.json"
ARXIV_PREFLIGHT = "paper/arxiv/PREFLIGHT.json"
ARXIV_ABSTRACT = "paper/arxiv/ABSTRACT_FIELD.txt"
H5_DECOMPOSITION = "results/v22/h5_decomposition.json"
FP_OPERATOR_NEXT = "results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.json"
FP_PRECONDITIONS = "results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.json"
FP_ROLLBACK = "results/v22_fp_adjudication_execution_automation/ROLLBACK_DRILLS.json"
FP_CSV_DRILLS = "results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.json"
FP_MISSING = "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json"
FP_OPERATOR_PACKET = "results/v22_fp_adjudication_human_package/OPERATOR_PACKET.json"
FP_TEMPLATE = "results/v22/fp_audit/execution/OWNER_DECISION.template.json"
FP_DECISION = "results/v22/fp_audit/execution/OWNER_DECISION.json"
REVENUE_EXECUTION = "results/revenue_field_execution/execution.json"
REVENUE_CASCADE = "results/revenue_field_cascade/cascade.json"
REVENUE_PACKAGE = "migration/revenue_field_draft/DECISION_PACKAGE.json"
REVENUE_NO_ADOPTION = "migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json"
REVENUE_DECISION = "migration/revenue_field_draft/OWNER_DECISION.json"
SEED_CONSEQUENCE = "results/v3x_seed521/decision_consequence/REPORT.json"
SEED_PACKAGE = "results/v3x_seed521/OWNER_PACKAGE.json"
SEED_READINESS = "results/v3x_seed521/owner_readiness/REPORT.json"
SEED_DECISION = "migration/seed521_owner/OWNER_DECISION.json"
GUARD_REHEARSAL = "results/v22_fp_adjudication_guard/GUARD_REHEARSAL.json"
GUARD_SCRIPT = "scripts/fp_adjudication_guard.py"
GUARD_OWNER_SH = "results/v22_fp_adjudication_guard/OWNER_GUARD.sh"
PREREG_DECISION = "results/provenance/prereg_v3_owner_decision.json"

# Stable inputs whose bytes pin this consolidation. They are upstream owner
# packages, source documents, scripts or non-closure evidence. Closure-phase and
# release-derived artifacts are deliberately absent: the dossier is itself a
# source-path artifact, so byte-pinning files the D107 order rewrites after the
# source commit makes a fixed point impossible (the wave-17 verifier's B2).
INPUTS = [
    SCRIPT,
    "Makefile",
    PREREG_PACKET,
    PREREG_PACK,
    "docs/HF_UPLOAD_RUNBOOK.md",
    ARXIV_ABSTRACT,
    "CITATION.cff",
    ".zenodo.json",
    H5_DECOMPOSITION,
    FP_OPERATOR_NEXT,
    FP_PRECONDITIONS,
    FP_ROLLBACK,
    FP_CSV_DRILLS,
    FP_MISSING,
    FP_OPERATOR_PACKET,
    FP_TEMPLATE,
    REVENUE_EXECUTION,
    REVENUE_CASCADE,
    REVENUE_PACKAGE,
    REVENUE_NO_ADOPTION,
    SEED_CONSEQUENCE,
    SEED_PACKAGE,
    SEED_READINESS,
    GUARD_REHEARSAL,
    GUARD_SCRIPT,
    GUARD_OWNER_SH,
    "docs/W14_FP_ADJUDICATION_GUARD_REPORT.md",
]

# Volatile generated evidence the dossier may read semantically but may not
# byte-pin or transcribe. `index`, `preflight`, `cross_gzip` and
# `offline_proof` are the D107 close phases. `source_derived_package` and
# `release_derived_evidence` are not closure layers, but they are regenerated
# from the same release/evidence cascade and were part of the stale byte-pin
# failure; they are treated with the same rule.
VOLATILE_DEPENDENCIES = {
    HF_PLAN: {
        "phase": "index",
        "semantic_use": "not-uploaded state, target, mode, blocker presence and step count; exact commands stay in the current plan",
    },
    HF_OFFLINE: {
        "phase": "offline_proof",
        "semantic_use": "not-uploaded state and package/rebuild/dry-run verdicts",
    },
    HF_CROSS_GZIP: {
        "phase": "cross_gzip",
        "semantic_use": "the reproducibility summary, not archive bytes or source pins",
    },
    ARXIV_PREFLIGHT: {
        "phase": "preflight",
        "semantic_use": "abstract check names/statuses with hashes removed",
    },
    ARXIV_MANIFEST: {
        "phase": "source_derived_package",
        "semantic_use": "package verification booleans/counts, not tarball or member hashes",
    },
    HF_VIEWER: {
        "phase": "release_derived_evidence",
        "semantic_use": "the card-statement verdict only",
    },
    "paper/malha.pdf": {
        "phase": "source_derived_package",
        "semantic_use": "existence as the committed compiled paper; no page count, bytes or hash are carried",
    },
}

# Byte pinning is opt-in, not the default. Every present artifact row that is
# neither self-generated nor a declared volatile follower must appear here.
# The list is deliberately explicit: a future downstream artifact cannot become
# a silent stable pin merely by being added to an item row. It has to be
# classified as volatile, or reviewed and added here as a stable upstream input.
PINNED_STABLE_ARTIFACTS = frozenset((
    ".zenodo.json",
    "CITATION.cff",
    "Makefile",
    "PRE-REGISTRATION-V3.md",
    "docs/HF_UPLOAD_RUNBOOK.md",
    "docs/PREREG_V3_EXECUTION_CERTIFICATE.md",
    "docs/PREREG_V3_EXECUTION_PACK.md",
    "docs/PREREG_V3_OWNER_EXECUTION_PACKET.md",
    "docs/PREREG_V3_OWNER_PACKAGE.md",
    "docs/PREREG_V3_TAG_RUNBOOK.md",
    "docs/REVENUE_FIELD_DECISION_ANALYSIS.md",
    "docs/REVENUE_FIELD_DECISION_DEEPENING.md",
    "docs/REVENUE_FIELD_EXECUTION_DEEPENING.md",
    "docs/REVENUE_FIELD_LINEAGE.md",
    "docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md",
    "docs/REVENUE_FIELD_OWNER_DECISION.md",
    "docs/V3X_SEED521_ADOPTION.md",
    "docs/V3X_SEED521_BLAST_RADIUS.md",
    "docs/V3X_SEED521_LINEAGE.md",
    "docs/V3X_SEED521_OWNER_PACKAGE.md",
    "docs/V3X_SEED521_OWNER_READINESS.md",
    "docs/V3X_SEED521_OWNER_REHEARSAL.md",
    "docs/V3X_SEED521_REMEDIATION.md",
    "docs/W14_FP_ADJUDICATION_GUARD_REPORT.md",
    "docs/W16_FP_ADJUDICATION_EXECUTION_AUTOMATION_REPORT.md",
    "migration/adoption_revenue_draft/v3x_adoption.patch",
    "migration/gen3_draft/PINNED_TESTS.json",
    "migration/gen3_draft/gate.patch",
    "migration/gen3_draft/src.patch",
    "migration/revenue_field_draft/01_mechanism.patch",
    "migration/revenue_field_draft/02_option_C_defaults.patch",
    "migration/revenue_field_draft/02_option_W_defaults.patch",
    "migration/revenue_field_draft/DECISION_PACKAGE.json",
    "migration/revenue_field_draft/contracts_option_B.patch",
    "migration/revenue_field_draft/contracts_option_C.patch",
    "migration/revenue_field_draft/contracts_option_W.patch",
    "migration/revenue_field_draft/test_revenue_entry_points.py",
    "migration/revenue_field_no_adoption/NO_ADOPTION_PACKAGE.json",
    "migration/seed521_owner/ADOPTION_CORRECTED_PROTOCOL.draft.json",
    "paper/arxiv/ABSTRACT_FIELD.txt",
    "paper/malha.tex",
    "paper/refs.bib",
    "results/provenance/prereg_v3_certificate_observation.json",
    "results/provenance/prereg_v3_closure.json",
    "results/provenance/prereg_v3_execution_certificate.json",
    "results/provenance/prereg_v3_execution_pack.json",
    "results/provenance/prereg_v3_objects.json",
    "results/provenance/prereg_v3_owner_execution_packet.json",
    "results/provenance/prereg_v3_owner_package.json",
    "results/provenance/prereg_v3_owner_postflight.json",
    "results/provenance/prereg_v3_owner_preflight.json",
    "results/provenance/prereg_v3_proof.json",
    "results/provenance/tag_audit.json",
    "results/revenue_field_cascade/cascade.json",
    "results/revenue_field_execution/execution.json",
    "results/v22/design/confirmatory_601_660.json",
    "results/v22/design/subtle_701_730.json",
    "results/v22/episodes_v22.jsonl",
    "results/v22/fp_audit/execution/OWNER_DECISION.template.json",
    "results/v22/prereg_v3_provenance.json",
    "results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.json",
    "results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.md",
    "results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.json",
    "results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.md",
    "results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.json",
    "results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.md",
    "results/v22_fp_adjudication_execution_automation/ROLLBACK_DRILLS.json",
    "results/v22_fp_adjudication_execution_automation/ROLLBACK_DRILLS.md",
    "results/v22_fp_adjudication_guard/GUARD_REHEARSAL.json",
    "results/v22_fp_adjudication_guard/GUARD_REHEARSAL.md",
    "results/v22_fp_adjudication_guard/OWNER_GUARD.sh",
    "results/v22_fp_adjudication_guard/README.md",
    "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.json",
    "results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.md",
    "results/v22_fp_adjudication_human_package/OPERATOR_PACKET.json",
    "results/v22_fp_adjudication_human_package/OPERATOR_PACKET.md",
    "results/v3x_seed521/ADOPTION.json",
    "results/v3x_seed521/ADOPTION_LINEAGE.json",
    "results/v3x_seed521/ADOPTION_POSTANCHOR.json",
    "results/v3x_seed521/ADOPTION_POSTANCHOR_PROTOCOL.json",
    "results/v3x_seed521/ADOPTION_PROTOCOL.json",
    "results/v3x_seed521/ANCHOR_CAUSE.json",
    "results/v3x_seed521/OWNER_PACKAGE.json",
    "results/v3x_seed521/OWNER_REHEARSAL.json",
    "results/v3x_seed521/blast_radius/REPORT.json",
    "results/v3x_seed521/owner_readiness/REPORT.json",
    "results/v3x_seed521/remediation/REPORT.json",
    "scripts/fp_adjudication_guard.py",
    "scripts/frozen_base.py",
    "scripts/v3x_adoption.py",
    "scripts/v3x_adoption_lineage.py",
    "scripts/v3x_adoption_postanchor.py",
    "scripts/v3x_seed521_blast_radius.py",
    "scripts/v3x_seed521_owner_package.py",
    "scripts/v3x_seed521_owner_readiness.py",
    "scripts/v3x_seed521_owner_rehearsal.py",
    "scripts/v3x_seed521_remediation.py",
))

# Exact-artifact rows for these paths name the evidence and its refresh phase,
# never its bytes. Every file of the HF release index is in the index layer;
# the notes/receipts below are the later D107 layers or release-derived output.
def volatile_artifact_phase(rel: str) -> str | None:
    """Classify artifacts regenerated after the source/dossier phase.

    Exact names carry their precise D107 phase where one exists. The broader
    release, results/release, results/ci and paper/arxiv rules are deliberately
    conservative future-follower rules: a new downstream artifact in those
    locations is unpinned even before anyone teaches the dossier its semantics.
    `paper/arxiv/ABSTRACT_FIELD.txt` remains stable metadata because the dossier
    reads its wording directly; `paper/malha.pdf` does not, because only its
    existence matters here while the paper chain may rebuild its bytes.
    """
    exact = {
        HF_OFFLINE: "offline_proof",
        "docs/HF_OFFLINE_PROOF.md": "offline_proof",
        "results/release/hf_builder_cascade.json": "offline_proof",
        "docs/HF_BUILDER_CASCADE.md": "offline_proof",
        # D280 integration wiring: release_ordering.py groups these downstream
        # renderings/bindings with the offline-proof layer so regenerating them does
        # not look like source movement. Their own byte checks remain separate.
        "results/release/publication_evidence_package.json": "offline_proof",
        "docs/PUBLICATION_EVIDENCE_PACKAGE.md": "offline_proof",
        "results/owner_decision_execution_dossier/DOSSIER.json": "offline_proof",
        "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.json": "offline_proof",
        "results/owner_decision_execution_dossier/FIXEDPOINT_REHEARSAL.md": "offline_proof",
        "results/owner_decision_execution_dossier/OPERATOR_EVIDENCE_PACKET.json": "offline_proof",
        "docs/OWNER_DECISION_EXECUTION_DOSSIER.md": "offline_proof",
        "docs/OWNER_OPERATOR_EVIDENCE_PACKET.md": "offline_proof",
        HF_CROSS_GZIP: "cross_gzip",
        "docs/HF_CROSS_GZIP.md": "cross_gzip",
        ARXIV_PREFLIGHT: "preflight",
        "docs/PAPER_PREFLIGHT.md": "preflight",
        ARXIV_MANIFEST: "source_derived_package",
        "paper/malha.pdf": "source_derived_package",
        HF_VIEWER: "release_derived_evidence",
        "docs/HF_VIEWER_LOADABILITY.md": "release_derived_evidence",
    }
    if rel in exact:
        return exact[rel]
    if rel.startswith("release/"):
        return "index"
    if rel.startswith("results/ci/"):
        return "ci"
    if rel.startswith("results/release/"):
        return "release_derived_evidence"
    if rel.startswith("paper/arxiv/") and rel != ARXIV_ABSTRACT:
        return "source_derived_package"
    return None


PHRASE_FILES = ("CITATION.cff", ".zenodo.json", ARXIV_ABSTRACT, "paper/malha.tex", "paper/blog.md", "README.md", "llms.txt")

OWNER_DECISION_FILES = [
    PREREG_DECISION,
    FP_DECISION,
    REVENUE_DECISION,
    SEED_DECISION,
]

ITEM_ORDER = [
    "prereg_v3_push",
    "huggingface_upload",
    "arxiv_submission",
    "human_fp_adjudication",
    "revenue_field_choice",
    "seed521_choice",
    "guarded_close_choice",
]

REQUIRED_ITEM_KEYS = {
    "id",
    "owner_item",
    "status",
    "not_decided",
    "decision_file",
    "current_state",
    "exact_artifacts",
    "decision_space",
    "pre_execution_commands",
    "execution_commands",
    "verification_commands",
    "consequences",
    "rollback",
    "stop_conditions",
    "does_not_show",
}


def canon(obj: Any) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_path(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def load_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text())


def artifact(rel: str, role: str, *, expected: str = "present", self_generated: bool = False) -> dict[str, Any]:
    p = ROOT / rel
    row: dict[str, Any] = {
        "path": rel,
        "role": role,
        "expected": expected,
        "exists": p.exists(),
    }
    if self_generated:
        row["self_generated"] = True
        row["hashing"] = "not pinned inside the dossier it describes; --check regenerates and compares bytes"
        return row
    if expected.startswith("absent"):
        row["pinning"] = "not_applicable_absent_until_the_owner_decides"
        row["hashing"] = "nothing is pinned for a file whose required state is absence"
        return row
    phase = volatile_artifact_phase(rel)
    if phase is not None:
        row["pinning"] = "not_byte_pinned"
        row["dependency_phase"] = phase
        row["hashing"] = (
            "no byte hash or size is carried: this artifact is regenerated by the release/closure "
            "dependency cascade after source paths are fixed; the dossier carries only semantic fields "
            "and requires the artifact's own current check before execution"
        )
        return row
    if rel not in PINNED_STABLE_ARTIFACTS:
        row["pinning"] = "unclassified_not_byte_pinned"
        row["dependency_phase"] = "unclassified"
        row["hashing"] = (
            "no byte hash or size is carried: the path is neither an explicitly reviewed stable "
            "artifact nor a declared volatile follower; validation refuses the row until it is classified"
        )
        return row
    row["pinning"] = "byte_pinned_stable_input_or_upstream_artifact"
    if p.is_file():
        row["sha256"] = sha_path(p)
        row["bytes"] = p.stat().st_size
    return row


def input_hashes() -> dict[str, str | None]:
    return {rel: sha_path(ROOT / rel) if (ROOT / rel).is_file() else None for rel in INPUTS}


def strip_volatile_json(value: Any) -> Any:
    """Remove byte/commit/time fields from a small semantic projection.

    This is not a general JSON normalizer and is used only for fields copied into
    the dossier. Booleans, verdicts, counts of a fixed measurement design and
    wording remain visible; hashes, byte sizes, commit ids, trees and observation
    times do not.
    """
    volatile_exact = {
        "sha256", "hash", "bytes", "commit", "commit_time", "tree", "observed_at",
        "source_commit", "manifest_sha256", "sha256sums_sha256", "tarball_sha256",
        "tarball_bytes", "committed_pdf_sha256",
    }
    if isinstance(value, dict):
        return {
            k: strip_volatile_json(v)
            for k, v in value.items()
            if k not in volatile_exact and not k.endswith("_sha256")
        }
    if isinstance(value, list):
        return [strip_volatile_json(x) for x in value]
    return value


def closure_reference(reference: str, purpose: str, *, executor: str, owner_only: bool = False,
                      remote: bool = False) -> dict[str, Any]:
    return {
        "kind": "closure_phase_command_reference",
        "reference": reference,
        "command": None,
        "purpose": purpose,
        "writes": "whatever the current referenced artifact says; this dossier writes nothing",
        "executor": executor,
        "writes_to_remote": remote,
        "owner_only": owner_only,
        "why_not_transcribed": (
            "the command text is regenerated with source-commit, package-hash or remote-observation "
            "fields in a closure phase; copying those bytes here would recreate the stale fixed point"
        ),
    }


def command(text: str, purpose: str, *, writes: str, executor: str, remote: bool = False,
            owner_only: bool = False, exact_source: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {
        "kind": "shell_command",
        "command": text,
        "purpose": purpose,
        "writes": writes,
        "executor": executor,
        "writes_to_remote": remote,
        "owner_only": owner_only,
    }
    if exact_source:
        row["exact_source"] = exact_source
    return row


def manual(action: str, purpose: str, *, writes: str, remote: bool = True) -> dict[str, Any]:
    return {
        "kind": "owner_external_action",
        "action": action,
        "command": None,
        "purpose": purpose,
        "writes": writes,
        "executor": "owner",
        "writes_to_remote": remote,
        "owner_only": True,
        "why_no_shell_command": "no committed program may supply the owner action or account",
    }


def _steps_commands(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for s in steps:
        rows.append({
            "step": s["id"],
            "by": s["by"],
            "writes_to_remote": s["writes_to_remote"],
            "before": s["before"],
            "after": s["after"],
            "stop_if": s["stop_if"],
        })
    return rows


def prereg_item() -> dict[str, Any]:
    packet = load_json(PREREG_PACKET)
    pack = load_json(PREREG_PACK)
    artifacts = []
    for rel, pinned in packet["manifest"].items():
        expected = "absent_until_the_owner_decides" if pinned is None else "present"
        row = artifact(rel, "artifact pinned by the prereg-v3 owner execution packet manifest", expected=expected)
        if pinned is not None:
            row["packet_manifest_sha256"] = pinned
            row["matches_packet_manifest"] = row.get("sha256") == pinned
        artifacts.append(row)
    artifacts += [
        artifact(PREREG_PACKET, "machine-readable consolidated prereg-v3 owner execution packet"),
        artifact("docs/PREREG_V3_OWNER_EXECUTION_PACKET.md", "human rendering of the prereg-v3 owner execution packet"),
        artifact(REPORT_REL, "this dossier", self_generated=True),
        artifact(DOC_REL, "human rendering of this dossier", self_generated=True),
    ]
    templates = packet["decision_templates"]
    return {
        "id": "prereg_v3_push",
        "owner_item": "push the recorded `prereg-v3` tag object, or decline that push",
        "status": "open_no_owner_decision",
        "not_decided": True,
        "decision_file": {
            "path": PREREG_DECISION,
            "exists": (ROOT / PREREG_DECISION).exists(),
            "written_by": "the owner only; no lane script writes it",
            "template_command": "uv run python scripts/prereg_v3_owner_package.py decision-template --decision <push_with_waiver|decline_push>",
        },
        "current_state": {
            "verdict": packet["state"]["verdict"],
            "class": packet["state"]["class"],
            "exit": packet["state"]["exit"],
            "next_step": packet["state"]["next_step"],
            "next_step_by": packet["state"]["next_step_by"],
            "permitted_command": packet["state"]["permitted_command"],
            "certificate_blocking": packet["state"]["certificate"]["blocking"],
            "tag": packet["tag"],
            "ref": packet["ref"],
            "recorded": packet["recorded"],
            "verification_ok": packet["verification_ok"],
            "observation_boundary": "the committed readings are observations, not a promise about the remote now",
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            "push_with_waiver": {
                "template_present": "push_with_waiver" in templates,
                "accepted_findings": templates["push_with_waiver"]["accepted_findings"],
                "effect": "permits exactly the recorded tag object after the records and the fresh preflight agree",
            },
            "decline_push": {
                "template_present": "decline_push" in templates,
                "effect": "closes the owner question as a limitation without adding the remote ref",
            },
        },
        "pre_execution_commands": _steps_commands(packet["steps"][:2]),
        "execution_commands": [
            command(packet["commands"]["stage"], "rebuild the recorded tag object into an empty staged directory with the guard", writes="local scratch directory only", executor="program", exact_source=PREREG_PACKET),
            command(packet["commands"]["dry_run"], "push dry-run: exactly one new tag and nothing else", writes="nothing", executor="owner", remote=False, owner_only=True, exact_source=PREREG_PACKET),
            command(packet["commands"]["push"], "the only permitted push command", writes="refs/tags/prereg-v3 on the remote", executor="owner", remote=True, owner_only=True, exact_source=PREREG_PACKET),
        ],
        "verification_commands": [
            command(packet["commands"]["remote_listing"], "read the remote tag refs after the push", writes="nothing", executor="owner", exact_source=PREREG_PACKET),
            *_steps_commands(packet["steps"][3:]),
        ],
        "consequences": {
            "remote_effect_if_executed": "one annotated tag name for the recorded object; no branch and no other tag is pushed",
            "expected_remote_listing": packet["commands"]["remote_then_lists"],
            "post_execution_record_work": [s["id"] for s in packet["steps"][3:]],
            "registration_evidence_boundary": packet["not_shown"],
            "accepted_disclosures_if_push_with_waiver": templates["push_with_waiver"]["accepted_findings"],
        },
        "rollback": {
            "states": pack["rollback"],
            "does_not_undo": pack["rollback_does_not_undo"],
            "exact_remote_delete_command": packet["commands"]["rollback"],
        },
        "stop_conditions": [s["stop_if"] for s in packet["steps"]],
        "does_not_show": packet["not_shown"],
    }


def hf_item() -> dict[str, Any]:
    plan = load_json(HF_PLAN)
    offline = load_json(HF_OFFLINE)
    cross = load_json(HF_CROSS_GZIP)
    viewer = load_json(HF_VIEWER)
    artifacts = [
        artifact("release/hf-v2.2/MANIFEST.json", "committed Hugging Face release index manifest"),
        artifact(HF_PLAN, "machine-readable upload plan and remote observation"),
        artifact("release/hf-v2.2/UPLOAD_PLAN.md", "human rendering of the upload plan"),
        artifact("release/hf-v2.2/REMOTE_STATE.json", "observed public remote state used by the plan"),
        artifact("release/hf-v2.2/SHA256SUMS", "release checksums"),
        artifact("release/hf-v2.2/VERSIONS.json", "release version metadata"),
        artifact("release/hf-v2.2/BUILDINFO.json", "release build metadata"),
        artifact(HF_OFFLINE, "offline package/rebuild/dry-run proof receipt"),
        artifact("docs/HF_OFFLINE_PROOF.md", "human rendering and limits of the offline proof"),
        artifact(HF_CROSS_GZIP, "cross-gzip reproducibility receipt"),
        artifact("docs/HF_CROSS_GZIP.md", "human rendering of the cross-gzip receipt"),
        artifact(HF_VIEWER, "viewer-loadability receipt"),
        artifact("docs/HF_VIEWER_LOADABILITY.md", "human rendering of viewer loadability"),
        artifact("docs/HF_UPLOAD_RUNBOOK.md", "operator runbook"),
    ]
    steps = [
        closure_reference(f"{HF_PLAN}#steps[{i}].command", s["what"], executor="owner", owner_only=True, remote=i in (1, 2, 3))
        for i, s in enumerate(plan["steps"])
    ]
    return {
        "id": "huggingface_upload",
        "owner_item": "upload the v2.2 exploratory artifacts to the public Hugging Face dataset",
        "status": "open_not_uploaded_in_committed_plan",
        "not_decided": True,
        "decision_file": {
            "path": None,
            "exists": False,
            "written_by": "no dedicated HF owner-decision file exists; the owner acts through the token-holder runbook",
        },
        "current_state": {
            "mode": plan["mode"],
            "uploaded": plan["uploaded"],
            "offline_proof_uploaded": offline["uploaded"],
            "remote_state": plan["remote_state"],
            "target": plan["target"],
            "credential_present_when_planned": plan["credentials"]["present"],
            "blockers_present": bool(plan["blockers"]),
            "planned_step_count": len(plan["steps"]),
            "commands_carried_as": "references into the current upload plan, not copied command strings",
            "remote_observation_carried": False,
            "source_commit_carried": False,
            "evidence_boundary": "the plan and remote listing are committed observations of a closure phase; refresh and re-read them at the release head before execution",
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            "publish_at_a_closed_release_head": {
                "effect": "create the v2.1 freeze tag, upload the planned files, create v2.2-exploratory and verify the round trip",
                "requires": ["a closed release head", "current readiness records", "a token that can write only the target dataset repository"],
            },
            "do_not_publish": {
                "effect": "the public dataset remains as observed; the release stays local and exploratory",
                "requires": ["no token-scoped publish command"],
            },
        },
        "pre_execution_commands": [
            command("make release-order", "confirm HEAD is a closed release head", writes="nothing", executor="program"),
            command("make release-closure-check", "confirm the committed closure record is about HEAD", writes="nothing", executor="program"),
            command("make hf-readiness", "read the release records together", writes="nothing", executor="program"),
            command("make hf-readiness-attacks", "prove the stale-release attacks are refused", writes="nothing", executor="program"),
            command("make hf-offline-proof-check", "check the offline proof and rerun its stale-state rows", writes="nothing", executor="program"),
            command("make hf-cross-gzip-check", "check the cross-gzip receipt", writes="nothing", executor="program"),
            command("make hf-remote-compare", "compare the live public remotes with the committed observation", writes="nothing", executor="program"),
            command("make hf-publish HF_PUBLISH_FLAGS=--dry-run", "rebuild, compare, read remotes and write the plan without uploading", writes="release-plan artifacts", executor="program"),
            command("make hf-commands", "print the exact planned commands and credentials they need", writes="nothing", executor="program"),
            command("make hf-upload-gate", "local go/no-go; exit 0 ready with a credential, 3 ready without one, 2 not ready", writes="nothing", executor="program"),
        ],
        "execution_commands": steps,
        "verification_commands": [
            closure_reference(f"{HF_PLAN}#steps[{len(plan['steps']) - 1}].command", "download the published revision and check checksums", executor="owner", owner_only=True),
            command("docs/RELEASE_ORDERING.md steps h and i", "audit the returned copy and commit the publish record", writes="post-publication audit/record artifacts", executor="owner", owner_only=True),
        ],
        "consequences": {
            "effect_semantics": {
                "deletes_remote_paths": plan["effect"]["deleted"] != 0,
                "overwrites_root_readme": "README.md" in plan["effect"]["overwritten"],
                "leaves_other_remote_paths_untouched": plan["effect"]["remote_paths_left_untouched"] >= 0,
            },
            "target": plan["target"],
            "package_file_inventory_carried": False,
            "package_audit_ok": offline["package"]["audit"]["ok"],
            "rebuild_elsewhere_verdict": offline["package"]["rebuild_elsewhere"]["verdict"],
            "dry_run_hub_changed": offline["package"]["dry_run_replay"]["hub_changed"],
            "cross_gzip_summary": cross["summary"],
            "viewer_verdict": viewer["verdict"]["card_statement"],
        },
        "rollback": {
            "before_publish": "stop before the publish step; no remote write of the publish sequence has happened",
            "in_envelope_post_publish_commands": [],
            "post_publish": "no committed rollback command exists in the approved execution envelope",
            "scope_control": "the readiness grammar is written to fail upload plans carrying delete, repository-delete or tag-delete steps",
            "scope_control_evidence": ["upload_that_deletes", "repository_deletion_step", "tag_deletion_step"],
            "honest_boundary": "a public upload is therefore not covered by rollback evidence; treating it as reversible would invent a guarantee the repository does not have",
        },
        "stop_conditions": [
            "make hf-upload-gate exits 2",
            "make hf-remote-compare says either remote moved",
            "the planned dry-run is not byte-identical to the committed index",
            "the token scope is not limited to the target dataset repository",
            "the release head is not closed",
        ],
        "does_not_show": [
            "that the hub accepts any command",
            "that a particular token has the needed scope until the first write is attempted",
            "that the remote is still in the committed observed state",
            "that the hosted dataset viewer renders the rows; a person must inspect it after upload",
        ],
    }


def _phrase_counts() -> dict[str, dict[str, int]]:
    out = {}
    for rel in PHRASE_FILES:
        p = ROOT / rel
        text = p.read_text() if p.is_file() else ""
        out[rel] = {"not cheaper": text.count("not cheaper"), "not dearer": text.count("not dearer")}
    return out


def arxiv_item() -> dict[str, Any]:
    manifest = load_json(ARXIV_MANIFEST)
    preflight = load_json(ARXIV_PREFLIGHT)
    h5 = load_json(H5_DECOMPOSITION)
    counts = _phrase_counts()
    files_holding_directional = sorted(rel for rel, c in counts.items() if c["not cheaper"] or c["not dearer"])
    without_class = h5["contrasts"]["without_surface_form_class"]
    unresolved = without_class["decision"] == "not_resolved"
    metadata_gap = unresolved and bool(files_holding_directional)
    abstract_checks = [strip_volatile_json(c) for c in preflight["checks"] if "abstract" in c["check"].lower()]
    verification = manifest["verification"]
    verification_semantics = {
        k: verification[k]
        for k in (
            "bbl_reproduced_by_bibtex",
            "committed_pdf_text_equal",
            "deterministic_rebuild",
            "files_read_equal_files_shipped",
            "generated_macro_pruning_independently_recomputed",
            "pages_pdflatex",
            "pages_tectonic",
            "pending_boxes",
            "sources_equal_head",
            "undefined_references",
            "unused_generated_macro_definitions_in_package",
        )
        if k in verification
    }
    artifacts = [
        artifact(ARXIV_MANIFEST, "committed arXiv package manifest: hashes of the reproducible source package"),
        artifact(ARXIV_PREFLIGHT, "paper preflight report"),
        artifact("docs/PAPER_PREFLIGHT.md", "human rendering of the paper preflight"),
        artifact(ARXIV_ABSTRACT, "copy-ready abstract field exactly tied to CITATION.cff"),
        artifact("CITATION.cff", "citation metadata whose abstract is the submission abstract field"),
        artifact(".zenodo.json", "release metadata sharing the unresolved directional wording gap"),
        artifact("paper/malha.tex", "paper source read by the package"),
        artifact("paper/malha.pdf", "committed compiled paper"),
        artifact("refs.bib" if (ROOT / "refs.bib").exists() else "paper/refs.bib", "bibliography source used by the package"),
    ]
    # The bibliography lives inside the paper directory in this tree; do not emit a
    # misleading duplicate row if the fallback also does not exist.
    seen = set()
    artifacts = [a for a in artifacts if not (a["path"] in seen or seen.add(a["path"]))]
    return {
        "id": "arxiv_submission",
        "owner_item": "submit the paper source package to arXiv",
        "status": "open_not_submitted_and_metadata_wording_gap_unresolved" if metadata_gap else "open_not_submitted",
        "not_decided": True,
        "decision_file": {
            "path": None,
            "exists": False,
            "written_by": "no dedicated arXiv owner-decision file exists; category, license, comments and submission are owner/account actions",
        },
        "current_state": {
            "manifest_note": manifest["note"],
            "package_hash_fields_carried": False,
            "main": manifest["package"]["main"],
            "verification_semantics": verification_semantics,
            "abstract_field_hash_carried": False,
            "h5_without_surface_form_class_decision": without_class["decision"],
            "h5_interval_includes_zero": without_class["ci95"][0] <= 0 <= without_class["ci95"][1],
            "directional_phrase_counts_by_file": counts,
            "files_holding_directional_phrase": files_holding_directional,
            "metadata_wording_gap_present": metadata_gap,
            "evidence_boundary": "the manifest is evidence for the commit it was verified on; rebuild and recheck before any submission from a later head",
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            "submit_after_repair_and_recheck": {
                "effect": "the owner uses the arXiv account interface to create a public submission from the rebuilt source package",
                "requires": ["the directional abstract/metadata wording is corrected or explicitly accepted by the owner in a dated entry", "make arxiv-check and make paper-preflight-check pass at the submission head"],
            },
            "do_not_submit": {
                "effect": "nothing becomes public on arXiv; the package remains local reproducibility evidence",
                "requires": ["no owner account action"],
            },
        },
        "pre_execution_commands": [
            command("make arxiv-package", "rebuild the source package twice and compile it standalone", writes="paper/arxiv/MANIFEST.json and local package artifacts", executor="program"),
            command("make arxiv-check", "independently verify the package equals the committed manifest", writes="nothing", executor="program"),
            command("make paper-preflight", "rebuild the paper preflight report", writes="paper/arxiv/PREFLIGHT.json and rendering", executor="program"),
            command("make paper-preflight-check", "check the committed preflight report", writes="nothing", executor="program"),
        ],
        "execution_commands": [
            manual("submit the rebuilt source package through the arXiv web interface", "only the owner can make the public submission and choose account-scoped metadata", writes="a public arXiv submission"),
        ],
        "verification_commands": [
            command("make arxiv-check", "byte/package verification before submission", writes="nothing", executor="program"),
            manual("inspect the arXiv submission preview and metadata before final approval", "the submission form and arXiv's own TeX installation are outside this repository", writes="nothing before final approval"),
        ],
        "consequences": {
            "external_effect_if_executed": "a public submission exists under the owner's arXiv account",
            "abstract_checks": abstract_checks,
            "unrepaired_scientific_framing_gap": metadata_gap,
            "interactive_metadata_not_decided_here": ["arXiv category", "license", "comments", "whether the copy-ready abstract is corrected before use"],
            "not_tested_here": ["arXiv's own TeX installation", "arXiv's submission form"],
        },
        "rollback": {
            "before_submission": "stop before the owner approves the web submission; no remote effect",
            "in_envelope_post_submission_commands": [],
            "post_submission": "no committed rollback, withdrawal or replacement runbook exists in this repository",
            "honest_boundary": "the dossier therefore treats arXiv submission as outside rollback evidence; any post-submission remedy would need a new owner decision and a new audited runbook",
        },
        "stop_conditions": [
            "paper/arxiv/ABSTRACT_FIELD.txt, CITATION.cff or .zenodo.json still says `not cheaper` while the H5 artifact decision is `not_resolved`",
            "make arxiv-check or make paper-preflight-check fails",
            "the package was verified on another head and has not been rebuilt at the submission head",
            "the owner has not chosen category, license and metadata in the arXiv interface",
        ],
        "does_not_show": [
            "that arXiv accepts the package or metadata",
            "that the abstract wording is scientifically safe to submit while the gap is present",
            "that a submission can be reversed",
        ],
    }


def fp_item() -> dict[str, Any]:
    op = load_json(FP_OPERATOR_NEXT)
    pre = load_json(FP_PRECONDITIONS)
    rollback = load_json(FP_ROLLBACK)
    csv_drills = load_json(FP_CSV_DRILLS)
    missing = load_json(FP_MISSING)
    packet = load_json(FP_OPERATOR_PACKET)
    artifacts = [
        artifact(FP_OPERATOR_NEXT, "current operator-next state and guarded commands"),
        artifact("results/v22_fp_adjudication_execution_automation/OPERATOR_NEXT.md", "human rendering of operator-next"),
        artifact(FP_PRECONDITIONS, "owner/machine preconditions"),
        artifact("results/v22_fp_adjudication_execution_automation/OWNER_PRECONDITIONS.md", "human rendering of preconditions"),
        artifact(FP_ROLLBACK, "machine-readable rollback drill matrix"),
        artifact("results/v22_fp_adjudication_execution_automation/ROLLBACK_DRILLS.md", "human rendering of rollback drills"),
        artifact(FP_CSV_DRILLS, "returned-CSV validation drills"),
        artifact("results/v22_fp_adjudication_execution_automation/RETURNED_CSV_DRILLS.md", "human rendering of CSV drills"),
        artifact(FP_MISSING, "current missing-data audit"),
        artifact("results/v22_fp_adjudication_human_package/MISSING_DATA_AUDIT.md", "human rendering of missing-data audit"),
        artifact(FP_OPERATOR_PACKET, "operator packet and ordering invariant"),
        artifact("results/v22_fp_adjudication_human_package/OPERATOR_PACKET.md", "human rendering of operator packet"),
        artifact(FP_TEMPLATE, "owner decision template with every answer null"),
        artifact(FP_DECISION, "owner decision file", expected="absent_until_the_owner_decides"),
        artifact("docs/W16_FP_ADJUDICATION_EXECUTION_AUTOMATION_REPORT.md", "lane report and limits"),
    ]
    return {
        "id": "human_fp_adjudication",
        "owner_item": "run the human false-positive adjudication review",
        "status": "open_no_owner_decision_no_human_verdict",
        "not_decided": True,
        "decision_file": {
            "path": FP_DECISION,
            "exists": (ROOT / FP_DECISION).exists(),
            "written_by": "the owner only; every null in the template is replaced by a person",
            "template": FP_TEMPLATE,
        },
        "current_state": {
            "stage": op["stage"],
            "what": op["what"],
            "waits_on": op["waits_on"],
            "exit_code": op["exit_code"],
            "preflight": op["preflight"],
            "review_state": pre["review_state"],
            "machine_rows_ok": pre["machine_rows_ok"],
            "decision_present": pre["decision_present"],
            "decision_valid": pre["decision_valid"],
            "decision_problems": pre["decision_problems"],
            "missing_required_now": missing["missing_required_now"],
            "observed_rater_file_sets": len(missing["observed_rater_file_sets"]),
            "no_human_verdict_exists": True,
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            "two_raters": {"field": "design", "effect": "two people label and an adjudicator may be needed"},
            "single_rater": {"field": "design", "effect": "one person labels; second-rater and adjudicator fields stay null"},
            "unresolved_across_boundary_adjudicate": {"field": "unresolved_across_the_defensible_boundary", "effect": "the guarded close refuses while adjudication items are unresolved"},
            "unresolved_across_boundary_leave": {"field": "unresolved_across_the_defensible_boundary", "effect": "the guarded close can close with those items left open, as an explicit owner policy"},
        },
        "pre_execution_commands": [
            command(c, "current operator-next command", writes="as printed by the committed operator-next artifact", executor="owner/coordinator", exact_source=FP_OPERATOR_NEXT)
            for c in op["commands"]
        ],
        "execution_commands": [
            {
                "kind": "ordered_operator_steps",
                "ordering_invariant": packet["ordering_invariant"],
                "variables": packet["variables"],
                "steps": packet["steps"],
            }
        ],
        "verification_commands": [
            command("uv run python scripts/fp_adjudication_execution_automation.py owner-preconditions", "re-read owner and machine preconditions", writes="nothing", executor="program"),
            command("uv run python scripts/fp_adjudication_execution_automation.py operator-next", "re-read the exact current operator step", writes="nothing", executor="program"),
            command("uv run python scripts/fp_adjudication_execution_automation.py validate-csv --sheet <issued csv> --filled <returned csv>", "validate a returned adjudication CSV without copying answers", writes="nothing", executor="program"),
        ],
        "consequences": {
            "ordering_invariant": packet["ordering_invariant"],
            "external_human_effect_if_executed": "people see blinded review packets and may produce human labels; no model or program judges or resolves an item",
            "returned_csv_dispositions": sorted({r["observed"]["disposition"] for r in csv_drills["rows"] if "disposition" in r.get("observed", {})}),
            "csv_drills_ok": csv_drills["ok"],
            "rollback_drills_ok": rollback["ok"],
            "closure_coupling": "the same owner decision's policy feeds the guarded close item; no closure is rewritten after it is written",
        },
        "rollback": {
            "drill_matrix": rollback["rows"],
            "commands": rollback["commands"],
            "controls": rollback["controls"],
            "evidential_status": rollback["evidential_status"],
            "honest_boundary": "rollback is drilled before closure; a closure is not rewritten, and a closed review over a gap is named by audit rather than repaired",
        },
        "stop_conditions": [
            "the owner decision file is absent, malformed or still contains null answers",
            "a machine preflight row is wrong",
            "a returned CSV is malformed; it goes back for correction and is not imported",
            "a sheet is out and neither returned nor withdrawn",
            "a late adjudication file has not been taken back before closure",
        ],
        "does_not_show": [
            "who will write the owner decision",
            "that any person has judged an item",
            "any verdict, adjudication code or item id",
            "that partial abstention is intentional until a person confirms it",
        ],
    }


def revenue_item() -> dict[str, Any]:
    execution = load_json(REVENUE_EXECUTION)
    cascade = load_json(REVENUE_CASCADE)
    package = load_json(REVENUE_PACKAGE)
    noad = load_json(REVENUE_NO_ADOPTION)
    artifacts = [
        artifact(REVENUE_EXECUTION, "execution consequences and transcripts of the revenue-field choice"),
        artifact("docs/REVENUE_FIELD_EXECUTION_DEEPENING.md", "human rendering of execution consequences"),
        artifact(REVENUE_CASCADE, "staleness/cascade detector and rebuild order"),
        artifact(REVENUE_PACKAGE, "owner decision package"),
        artifact(REVENUE_NO_ADOPTION, "no-adoption package in force"),
        artifact("docs/REVENUE_FIELD_OWNER_DECISION.md", "human rendering of the owner decision package"),
        artifact("docs/REVENUE_FIELD_DECISION_ANALYSIS.md", "decision analysis"),
        artifact("docs/REVENUE_FIELD_DECISION_DEEPENING.md", "decision deepening"),
        artifact("docs/REVENUE_FIELD_LINEAGE.md", "field lineage"),
        artifact("docs/REVENUE_FIELD_MIGRATION_REHEARSAL.md", "migration rehearsal"),
        artifact(REVENUE_DECISION, "owner decision file", expected="absent_until_the_owner_decides"),
    ]
    for rel in package["patches"]:
        artifacts.append(artifact(f"migration/revenue_field_draft/{rel}", "draft patch for the revenue-field choice"))
    artifacts.append(artifact("migration/revenue_field_draft/test_revenue_entry_points.py", "draft gate test copied only inside an adoption transcript"))
    return {
        "id": "revenue_field_choice",
        "owner_item": "choose which revenue field prices new runs, or keep and declare the discrepancy",
        "status": "open_no_owner_decision_no_adoption_in_force",
        "not_decided": True,
        "decision_file": {
            "path": REVENUE_DECISION,
            "exists": (ROOT / REVENUE_DECISION).exists(),
            "written_by": "a person, on the committed D136 package, together with a dated owner entry",
        },
        "current_state": {
            "decision_in_force": execution["decision_in_force"],
            "owner_decision_file_present": execution["owner_decision_file_present"],
            "decided": execution["decided"],
            "applied_to_this_tree": execution["applied_to_this_tree"],
            "no_adoption_tree_outcome": noad["on_this_tree"],
            "created_files_absent_at_head": execution["created_files_absent_at_head"],
            "cascade_rebuild_required": cascade["rebuild_required"],
            "cascade_rebuild_order_valid": cascade["rebuild_order_valid"],
        },
        "exact_artifacts": artifacts,
        "decision_space": package["options"],
        "pre_execution_commands": [
            command(noad["commands"]["execute"], "execute the decision in force (currently no-adoption)", writes="nothing while no adoption is in force", executor="program", exact_source=REVENUE_NO_ADOPTION),
            command(noad["commands"]["adoption_gate"], "gate an adoption; shut while no valid owner decision and entry exist", writes="nothing", executor="program", exact_source=REVENUE_NO_ADOPTION),
            command(noad["commands"]["check"], "check the no-adoption package", writes="nothing", executor="program", exact_source=REVENUE_NO_ADOPTION),
        ],
        "execution_commands": execution["execution_transcripts"]["per_option"],
        "verification_commands": [
            command("make revenue-field-execution-check", "check the execution-deepening report", writes="nothing", executor="program"),
            command("make revenue-field-cascade-check", "check cascade freshness and ordering", writes="nothing", executor="program"),
        ],
        "consequences": {
            "edited_files": execution["edited_files"],
            "created_files": execution["created_files"],
            "artifact_rebuild_order": execution["execution_transcripts"]["artifact_rebuild_order"],
            "h5_sensitivity": execution["h5_sensitivity"],
            "freshness_closure": execution["freshness_closure"],
            "cascade_rebuild_order": cascade["rebuild_order"],
            "an_adoption_needs": noad["an_adoption_needs"],
        },
        "rollback": {
            "draft_rehearsal": execution["draft_rehearsal"],
            "honest_boundary": "the rehearsal restores scratch bytes for the patches; once applied and committed in the real tree, rollback is a new revert commit plus the cascade rebuilds, not an edit of history",
        },
        "stop_conditions": [
            "no dated owner entry authorizes edits to frozen files",
            "the owner decision file is absent or not written on the committed package",
            "the frozen gate has not been taught the authorized edit",
            "the no-adoption package refuses the tree",
            "a cascade artifact is stale and has not been rebuilt in order",
        ],
        "does_not_show": [
            "which option is correct as a matter of law or benchmark design",
            "that committed rows are repriced by any option in the package",
            "that a draft applied in scratch is adopted here",
        ],
    }


def seed_item() -> dict[str, Any]:
    consequence = load_json(SEED_CONSEQUENCE)
    readiness = load_json(SEED_READINESS)
    artifacts = []
    for row in consequence["owner_packet"]["artifacts"]:
        # Reuse the exact packet inventory but verify the bytes in this build rather
        # than trusting the copied hash. Self-generated rows of D230 keep their
        # no-self-pin rule; this dossier is separately self-checked.
        copied = artifact(row["path"], row["role"], expected=row["expected"], self_generated=row.get("self_generated", False))
        for k in ("use", "owner_package_pin_sha256"):
            if k in row:
                copied[k] = row[k]
        if "owner_package_pin_sha256" in copied and copied.get("sha256"):
            copied["matches_owner_package_pin"] = copied["sha256"] == copied["owner_package_pin_sha256"]
        artifacts.append(copied)
    artifacts += [
        artifact(REPORT_REL, "this dossier", self_generated=True),
        artifact(DOC_REL, "human rendering of this dossier", self_generated=True),
    ]
    return {
        "id": "seed521_choice",
        "owner_item": "choose what to do with the seed-521 generator/correction design",
        "status": "open_no_owner_decision_negative_result_preserved",
        "not_decided": True,
        "decision_file": consequence["owner_packet"]["decision_file"] | {"exists": (ROOT / SEED_DECISION).exists()},
        "current_state": {
            "verdict": consequence["verdict"],
            "no_adoption_decision": consequence["no_adoption_decision"],
            "negative_result_preservation": consequence["negative_result_preservation"],
            "owner_packet_complete": consequence["owner_packet"]["artifact_packet_complete_before_this_lane_s_outputs"],
            "owner_packet_pins_current": consequence["owner_packet"]["artifact_packet_pins_current"],
            "decision_file_exists": (ROOT / SEED_DECISION).exists(),
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            opt: {
                "what": row["what"],
                "requires": row.get("requires", []),
                "what_a_valid_decision_can_close": consequence["counterfactuals"]["option_consequences"][opt]["what_a_valid_decision_can_close"],
                "what_the_decision_file_alone_does_not_create": consequence["counterfactuals"]["option_consequences"][opt]["what_the_decision_file_alone_does_not_create"],
            }
            for opt, row in consequence["implementation_readiness"]["by_option"].items()
        },
        "pre_execution_commands": [
            command(consequence["owner_packet"]["exact_execution_interfaces"]["owner_check_make_target"], "check the owner package before any decision", writes="nothing", executor="program", exact_source=SEED_CONSEQUENCE),
            command(consequence["owner_packet"]["exact_execution_interfaces"]["readiness_check_make_target"], "check implementation-readiness evidence", writes="nothing", executor="program", exact_source=SEED_CONSEQUENCE),
            command(consequence["owner_packet"]["exact_execution_interfaces"]["decision_template"], "print the owner decision template for one option", writes="stdout only", executor="program", exact_source=SEED_CONSEQUENCE),
        ],
        "execution_commands": {
            "interfaces": consequence["owner_packet"]["exact_execution_interfaces"],
            "forward_transcripts_by_option": {opt: row["forward_transcript"] for opt, row in consequence["implementation_readiness"]["by_option"].items()},
        },
        "verification_commands": {
            "interfaces": {k: v for k, v in consequence["owner_packet"]["exact_execution_interfaces"].items() if k.endswith("make_target") or k == "status_make_target"},
            "verify_transcripts_by_option": {opt: row["verify_transcript"] for opt, row in consequence["implementation_readiness"]["by_option"].items()},
        },
        "consequences": {
            "implementation_readiness": consequence["implementation_readiness"],
            "counterfactuals": consequence["counterfactuals"],
            "negative_result_preservation": consequence["negative_result_preservation"],
            "readiness_walk_verdict": readiness["verdict"],
        },
        "rollback": {
            "rollback_transcripts_by_option": {opt: row["rollback_transcript"] for opt, row in consequence["implementation_readiness"]["by_option"].items()},
            "rollback_restores_the_work_tree": consequence["implementation_readiness"]["rollback_restores_the_work_tree"],
            "rollback_restores_the_battery": consequence["implementation_readiness"]["rollback_restores_the_battery"],
            "honest_boundary": "the readiness walk restores the work tree but not every battery state; the dossier keeps that negative consequence visible rather than calling rollback clean",
        },
        "stop_conditions": [
            "the owner decision file is absent or not valid",
            "the preflight for the chosen option does not say go",
            "the negative result would be rewritten or the artifact of record replaced without a new protocol",
            "P_patch is attempted while the lineage guards it trips by design are not explicitly handled",
            "G_adopt_gen3 is treated as measured on an agent: it is not",
        ],
        "does_not_show": {
            "not_measured_by_source_package": consequence["not_measured"],
            "lane_boundaries": [
                "that any option is adopted",
                "that a rollback restores every check state",
            ],
        },
    }


def _make_target_recipe(target: str) -> list[str]:
    lines = (ROOT / "Makefile").read_text().splitlines()
    out, inside = [], False
    for line in lines:
        if re.match(rf"^{re.escape(target)}(?:\s*:)", line):
            inside = True
            out.append(line)
            continue
        if inside:
            if line.startswith("\t") or not line.strip():
                out.append(line)
                continue
            break
    return out


def guarded_close_item() -> dict[str, Any]:
    rehearsal = load_json(GUARD_REHEARSAL)
    fp_pre = load_json(FP_PRECONDITIONS)
    recipe = _make_target_recipe("fp-close")
    recipe_text = "\n".join(recipe)
    guard_rows = rehearsal.get("rows", [])
    gaps = {}
    for row in guard_rows:
        answer = row.get("answers")
        if answer:
            gaps.setdefault(answer, []).append(row.get("id"))
    artifacts = [
        artifact(GUARD_SCRIPT, "guarded close/import/take-back/audit implementation"),
        artifact(GUARD_REHEARSAL, "machine-readable guard rehearsal"),
        artifact("results/v22_fp_adjudication_guard/GUARD_REHEARSAL.md", "human rendering of the guard rehearsal"),
        artifact(GUARD_OWNER_SH, "owner/operator shell commands printed by the rehearsal"),
        artifact("results/v22_fp_adjudication_guard/README.md", "guard artifact README"),
        artifact("docs/W14_FP_ADJUDICATION_GUARD_REPORT.md", "lane report and limits"),
        artifact("Makefile", "current wiring of `make fp-close`"),
        artifact(FP_DECISION, "FP owner decision file whose policy feeds G03", expected="absent_until_the_owner_decides"),
    ]
    return {
        "id": "guarded_close_choice",
        "owner_item": "whether `make fp-close` stays pointed at the guarded close",
        "status": "open_currently_wired_to_guarded_close_no_owner_choice",
        "not_decided": True,
        "decision_file": {
            "path": FP_DECISION,
            "exists": (ROOT / FP_DECISION).exists(),
            "written_by": "the owner only; the closure policy field is part of the FP owner decision, while the Makefile wiring itself has no separate owner-decision template",
        },
        "current_state": {
            "make_fp_close_recipe": recipe,
            "wired_to_guarded_close": "scripts/fp_adjudication_guard.py close" in recipe_text,
            "direct_protocol_close_in_recipe": "scripts/fp_protocol.py close" in recipe_text,
            "guard_rehearsal_ok": rehearsal.get("ok"),
            "owner_policy_available": fp_pre["decision_present"] and fp_pre["decision_valid"],
            "guard_rehearsal_rows": len(guard_rows),
            "gap_rows": gaps,
        },
        "exact_artifacts": artifacts,
        "decision_space": {
            "keep_guarded_close": {
                "effect": "`make fp-close` continues to refuse closure over an unwithdrawn sheet, an untaken late file or unresolved across-boundary items under `adjudicate`",
                "requires": ["no Makefile edit", "the FP owner decision supplies the closure policy before a real close"],
            },
            "return_to_unguarded_close": {
                "effect": "the D208 protection is removed from the convenience target; the direct D116 closure again does what D196 found",
                "requires": ["an explicit owner-authored dated entry and the D208 reversal path"],
                "lane_position": "enumerated because it is the owner question; not recommended, not executed and not implemented by this dossier",
            },
        },
        "pre_execution_commands": [
            command("make fp-close-audit A=<id> B=<id2>", "name which D196 gap a review is in before closure", writes="nothing", executor="program"),
            command("uv run python scripts/fp_adjudication_guard.py close --a <id> --b <id2> --dry-run", "guarded close dry-run; writes nothing", writes="nothing", executor="program"),
        ],
        "execution_commands": [
            command("make fp-close A=<id> B=<id2> DRY=1", "guarded close dry-run through the current Makefile wiring", writes="nothing", executor="program"),
            command("make fp-close A=<id> B=<id2>", "guarded close of a real review only after the FP adjudication prerequisites and owner policy exist", writes="the review closure record", executor="owner/coordinator", owner_only=True),
        ],
        "verification_commands": [
            command("make fp-adjudication-guard-verify", "check guard rehearsal coherence read-only", writes="nothing", executor="program"),
            command("make fp-close-audit A=<id> B=<id2>", "audit the open or closed review for the four gaps", writes="nothing", executor="program"),
        ],
        "consequences": {
            "guards": {
                "G01": "a sheet out and not withdrawn blocks closure",
                "G02": "a late file applied after withdrawal and not taken back blocks closure",
                "G03": "owner policy `adjudicate` blocks closure while across-boundary disagreements are unresolved",
                "G04": "an all-empty adjudication file is not imported",
                "G05": "a written closure is not rewritten",
            },
            "if_guarded": "failed preconditions write nothing; the review remains open and repairable before closure",
            "if_unguarded_reversion_were_chosen": "the four gaps documented by D196 are again reachable through the convenience path; this dossier does not weaken the guard",
        },
        "rollback": {
            "before_close": "a refused or dry-run close writes nothing; adjudication rollback is the drill matrix in the human-FP item",
            "after_close": "no committed command rewrites or removes a closure; G05 refuses closure rewriting",
            "wiring_reversal": "D208's own reversal clause is the only documented path back for the wiring and would itself need explicit owner authorization; it is not executed here",
            "honest_boundary": "closure rollback is therefore intentionally asymmetric: pre-close refusal is cheap, post-close repair is audit/disclosure rather than silent removal",
        },
        "stop_conditions": [
            "the FP owner decision file is absent or invalid, so G03 cannot be evaluated on a real review",
            "a dry-run close prints any G01/G02/G03/G05 refusal",
            "`make fp-close` no longer calls scripts/fp_adjudication_guard.py close",
            "anyone proposes editing history to remove a written closure",
        ],
        "does_not_show": [
            "that keeping the guarded close has been chosen by the owner",
            "that a real review is ready to close",
            "that the unguarded direct script is repaired; it intentionally remains historical",
        ],
    }


def build() -> dict[str, Any]:
    items = [prereg_item(), hf_item(), arxiv_item(), fp_item(), revenue_item(), seed_item(), guarded_close_item()]
    by_id = {x["id"]: x for x in items}
    report = {
        "_schema": SCHEMA,
        "_note": "Generated by scripts/owner_decision_execution_dossier.py. Post hoc. It organizes execution evidence and makes no owner decision.",
        "decision": DECISION,
        "lane": LANE,
        "status": "post_hoc_no_owner_decision",
        "generated_by": SCRIPT,
        "dependency_repair": {
            "decision": DEPENDENCY_REPAIR_DECISION,
            "rule": "stable upstream inputs are byte-pinned; closure-phase and release-derived artifacts are read only through semantic fields and command references",
            "owner_dossier_phase": "source: build after the stable owner packets and before the D107 index layer",
            "closure_phase_rule": "D107 index/preflight/cross_gzip/offline_proof artifacts are refreshed after source paths are fixed; their own gates, not this dossier's byte pins, are the evidence of currency",
            "volatile_dependencies": VOLATILE_DEPENDENCIES,
            "order_hardening_decision": ORDER_HARDENING_DECISION,
            "stable_pinning_rule": "only paths explicitly reviewed in PINNED_STABLE_ARTIFACTS may carry a byte pin",
            "future_follower_default": "unclassified artifacts are not byte-pinned and validation refuses them until classified",
            "volatile_transcription_rule": "volatile hash, byte, commit, observation and command values are refused in semantic owner-item fields",
            "fixedpoint_rehearsal": FIXEDPOINT_REL,
        },
        "inputs_sha256": input_hashes(),
        "owner_items_in_order": ITEM_ORDER,
        "owner_items": by_id,
        "global_state": {
            "owner_decision_files": {rel: {"exists": (ROOT / rel).exists(), "path": rel} for rel in OWNER_DECISION_FILES},
            "no_owner_decision_file_exists": not any((ROOT / rel).exists() for rel in OWNER_DECISION_FILES),
            "nothing_pushed_uploaded_submitted_adjudicated_or_adopted_here": True,
            "remote_observations_are_not_live_guarantees": True,
            "future_head_refresh_required": True,
        },
        "cross_item_execution_boundaries": [
            {
                "id": "external_public_actions_are_not_byte_reversible",
                "items": ["huggingface_upload", "arxiv_submission"],
                "reading": "both have public external effects and no committed post-effect rollback command in the execution envelope",
            },
            {
                "id": "fp_policy_couples_adjudication_and_close",
                "items": ["human_fp_adjudication", "guarded_close_choice"],
                "reading": "the same owner decision file supplies rater/adjudicator identity and the unresolved-across-boundary policy read by G03",
            },
            {
                "id": "scientific_wording_blocks_arxiv_submission_until_owner_action",
                "items": ["arxiv_submission"],
                "reading": (
                    "the copy-ready metadata still carries a directional phrase for an unresolved H5 contrast in the committed tree"
                    if by_id["arxiv_submission"]["current_state"]["metadata_wording_gap_present"]
                    else "the copy-ready metadata does not currently carry the directional phrase for the unresolved H5 contrast; the stop remains armed if that gap returns"
                ),
            },
            {
                "id": "frozen_file_choices_need_explicit_owner_entries",
                "items": ["revenue_field_choice", "seed521_choice"],
                "reading": "both can require edits under frozen paths; no execution transcript begins without a dated owner authorization",
            },
        ],
        "verification": {
            "check_command": "uv run python scripts/owner_decision_execution_dossier.py --check",
            "make_check_command": "make owner-decision-dossier-check",
            "verify_command": "uv run python scripts/owner_decision_execution_dossier.py verify",
        },
    }
    report["verdict"] = {
        "seven_owner_items_present": list(report["owner_items"]) == ITEM_ORDER,
        "all_items_not_decided": all(x["not_decided"] for x in items),
        "all_items_have_exact_artifacts_consequences_rollback_and_commands": all(
            x["exact_artifacts"] and x["consequences"] and x["rollback"] and x["pre_execution_commands"] and x["execution_commands"] and x["verification_commands"]
            for x in items
        ),
        "no_owner_decision_file_exists": report["global_state"]["no_owner_decision_file_exists"],
        "no_decision_made_by_this_lane": True,
    }
    return report


def _yn(x: bool) -> str:
    return "yes" if x else "no"


def render(rep: dict[str, Any]) -> str:
    L = [
        "# Owner decision execution dossier (D241, post hoc)",
        "",
        f"Generated by `{SCRIPT}` from `{REPORT_REL}`. Do not edit by hand; `make owner-decision-dossier-check` regenerates and compares it.",
        "",
        "This dossier consolidates the execution evidence for the seven owner items left open by the wave-16 verifier. **It makes none of the decisions.** No tag is pushed, nothing is uploaded or submitted, no person is asked to adjudicate by this artifact, no revenue or seed-521 option is adopted, and the guarded close is not repointed.",
        "",
        "Stable owner-package commands below are exact because they are copied or derived from the committed stable inputs at build time. Commands that live in closure-phase artifacts are **references**, not transcriptions: the upload plan and package manifests carry source-commit, hash and remote-observation bytes that the D107 order must regenerate after source paths are fixed. They are not executed here. Remote observations remain observations, not live guarantees; every external action must be preceded by the refresh/go-no-go command its own row names at the then-current head.",
        "",
        f"Dependency repair `{DEPENDENCY_REPAIR_DECISION}` plus order hardening `{ORDER_HARDENING_DECISION}`: stable upstream inputs remain byte-pinned only when explicitly classified, while closure-phase/release-derived artifacts carry no byte hash in this dossier. The scratch fixed-point rehearsal is `{FIXEDPOINT_REL}`; its negative controls mutate a stable input, forge a future-follower pin, transcribe volatile command/hash provenance and flip semantic upload state.",
        "",
        "| owner item | state now | owner decision file | execution boundary | rollback boundary |",
        "|---|---|---|---|---|",
    ]
    for item_id in ITEM_ORDER:
        x = rep["owner_items"][item_id]
        df = x["decision_file"].get("path") or "no dedicated file"
        exists = x["decision_file"].get("exists")
        df = df + (" (present)" if exists else " (absent)" if x["decision_file"].get("path") else "")
        execution = x["execution_commands"]
        if isinstance(execution, dict):
            exdesc = "interfaces/transcripts in JSON"
        elif execution and execution[0].get("kind") == "owner_external_action":
            exdesc = "owner external action; no shell command"
        elif execution and execution[0].get("kind") == "closure_phase_command_reference":
            exdesc = f"{len(execution)} references into the current closure-phase plan"
        else:
            exdesc = f"{len(execution)} exact command/group rows"
        rollback = x["rollback"].get("honest_boundary") or x["rollback"].get("post_publish") or x["rollback"].get("post_submission") or "see state rollback table"
        L.append(f"| `{item_id}` | {x['status']} | `{df}` | {exdesc} | {rollback} |")
    L += ["", "## Global stops", ""]
    L += [
        "- No known owner decision file exists in this tree: `" + _yn(rep["global_state"]["no_owner_decision_file_exists"]) + "`.",
        "- A future integration or release commit can stale the underlying package evidence. The dossier is current only as a consolidation of the stable artifacts it hashes plus the semantic closure-phase fields it declares; it is not release authorization at a later head.",
        "- Public external effects are not treated as reversible merely because a local artifact can be rebuilt.",
    ]
    for row in rep["cross_item_execution_boundaries"]:
        L.append(f"- **{row['id']}** ({', '.join(f'`{x}`' for x in row['items'])}): {row['reading']}")
    L += ["", "## Item details", ""]
    for item_id in ITEM_ORDER:
        x = rep["owner_items"][item_id]
        L += [
            f"### `{item_id}` — {x['owner_item']}",
            "",
            f"- Status: **{x['status']}**; not decided: **{_yn(x['not_decided'])}**.",
            f"- Exact artifact rows in the JSON: **{len(x['exact_artifacts'])}**; present stable rows carry a build-time SHA-256, while rows marked `not_byte_pinned` are closure/release dependencies carried by phase rather than bytes.",
            "- Stop conditions:",
        ]
        L += [f"  - {s}" for s in x["stop_conditions"]]
        L.append("- Commands and execution rows are in the JSON under `pre_execution_commands`, `execution_commands` and `verification_commands`; rollback is under `rollback`. The Markdown does not transcribe them.")
        if item_id == "arxiv_submission":
            gap = x["current_state"]["metadata_wording_gap_present"]
            L.append(f"- Scientific-framing stop: metadata/submission files carry directional wording for an unresolved H5 contrast: **{_yn(gap)}**.")
        if item_id == "huggingface_upload":
            L.append("- Rollback truth: the approved command envelope contains no post-publish delete/tag-delete rollback command.")
        if item_id == "guarded_close_choice":
            wired = x["current_state"]["wired_to_guarded_close"]
            L.append(f"- Current wiring: `make fp-close` calls the guarded close: **{_yn(wired)}**. This dossier does not repoint it.")
        L.append("")
    L += [
        "## What this does not show",
        "",
        "- That the owner has chosen anything, or should.",
        "- That a committed remote observation still describes the remote now.",
        "- That an external upload, tag push or arXiv submission can be undone byte-for-byte.",
        "- That a human false-positive verdict exists. None does.",
        "- That any negative result or unresolved registered contrast has moved. None is rescored here.",
        "",
        "## Check",
        "",
        "`uv run python scripts/owner_decision_execution_dossier.py --check` (the first command of `make owner-decision-dossier-check`) regenerates the dossier and scratch fixed-point rehearsal in memory, compares all committed generated files byte-for-byte, verifies the seven-item schema, resolves explicitly classified stable artifact hashes, refuses byte pins on closure/release dependencies and unclassified future followers, scans owner-item semantics for volatile command/hash/provenance transcription, checks the known owner-decision files are absent, checks source-specific open states, and refuses hidden weakening of the guarded close. `uv run python scripts/owner_decision_execution_dossier.py verify` is the read-only committed-record check.",
    ]
    return "\n".join(L) + "\n"


# --------------------------------------------------------------- fixed-point rehearsal

def dependency_paths(rep: dict[str, Any]) -> list[str]:
    """Every file a scratch copy needs for `build()` and `validate_report()`."""
    paths = set(INPUTS) | set(VOLATILE_DEPENDENCIES) | set(PHRASE_FILES)
    paths.add("scripts/hf_readiness.py")
    for item in rep["owner_items"].values():
        for row in item["exact_artifacts"]:
            if row.get("expected", "present") == "present":
                paths.add(row["path"])
    # The dossier's own outputs are not dependencies. The rehearsal writes the
    # in-memory baseline into scratch before validating it; copying the committed
    # outputs instead would make the rehearsal digest depend on the artifact it
    # is supposed to check.
    paths.discard(REPORT_REL)
    paths.discard(DOC_REL)
    paths.discard(FIXEDPOINT_REL)
    paths.discard(FIXEDPOINT_DOC_REL)
    return sorted(paths)


def copy_dependency_tree(rep: dict[str, Any], dst: Path) -> dict[str, int]:
    files = 0
    nbytes = 0
    for rel in dependency_paths(rep):
        src = ROOT / rel
        if not src.is_file():
            continue
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        data = src.read_bytes()
        out.write_bytes(data)
        files += 1
        nbytes += len(data)
    return {"files": files, "bytes": nbytes}


def load_scratch_module(scratch: Path):
    script = scratch / SCRIPT
    name = "owner_decision_execution_dossier_scratch_" + sha_bytes(str(script).encode())[:16]
    spec = importlib.util.spec_from_file_location(name, script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load scratch module {script}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def mutate_scalar(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, float):
        return value + 1.0
    if isinstance(value, str):
        return value + "-volatile-fixedpoint-rehearsal"
    return value


def mutate_volatile_json(value: Any) -> Any:
    """Change byte/commit/hash/count fields of one volatile artifact copy.

    The mutation deliberately leaves verdicts and not-uploaded state alone. It is
    a rehearsal of closure regeneration, not a model of every legal rewrite: if a
    dossier field changes here, that field was still byte- or provenance-dependent.
    """
    exact = {
        "sha256", "hash", "bytes", "commit", "commit_time", "tree", "observed_at",
        "source_commit", "manifest_sha256", "sha256sums_sha256", "tarball_sha256",
        "tarball_bytes", "committed_pdf_sha256", "n_files", "added",
        "remote_paths_left_untouched", "head_at_info", "head_at_refs",
    }
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in exact or k.endswith("_sha256"):
                out[k] = mutate_scalar(v) if not isinstance(v, (dict, list)) else mutate_volatile_json(v)
            elif k == "command" and isinstance(v, str):
                out[k] = v + " # volatile-fixedpoint-rehearsal"
            else:
                out[k] = mutate_volatile_json(v)
        return out
    if isinstance(value, list):
        return [mutate_volatile_json(x) for x in value]
    return value


def mutate_volatile_files(scratch: Path, rels: list[str]) -> dict[str, int]:
    json_files = 0
    text_files = 0
    for rel in rels:
        p = scratch / rel
        if not p.is_file():
            continue
        if rel.endswith(".json"):
            data = json.loads(p.read_text())
            p.write_text(json.dumps(mutate_volatile_json(data), indent=1, sort_keys=True, ensure_ascii=False) + "\n")
            json_files += 1
        else:
            with p.open("a") as fh:
                fh.write("\nvolatile fixed-point rehearsal mutation\n")
            text_files += 1
    return {"json_files": json_files, "text_files": text_files}


def fixedpoint_rehearsal() -> dict[str, Any]:
    """Run the dossier build in scratch, mutate volatile closure bytes, then rebuild.

    Nothing in the committed tree is changed. The positive row must be byte-for-byte
    fixed; the negative stable-input control must move the dossier, proving that the
    redesign has not simply stopped depending on evidence.
    """
    base_report = build()
    with tempfile.TemporaryDirectory(prefix="owner-dossier-fixedpoint-") as tmp:
        scratch = Path(tmp) / "tree"
        scratch.mkdir()
        copied = copy_dependency_tree(base_report, scratch)
        mod = load_scratch_module(scratch)
        for rel in (mod.REPORT_REL, mod.DOC_REL):
            p = scratch / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("")
        before = mod.build()
        before_bytes = mod.canon(before)
        (scratch / mod.REPORT_REL).parent.mkdir(parents=True, exist_ok=True)
        (scratch / mod.REPORT_REL).write_text(before_bytes)
        (scratch / mod.DOC_REL).parent.mkdir(parents=True, exist_ok=True)
        (scratch / mod.DOC_REL).write_text(mod.render(before))
        shape_errors = mod.validate_report(before)
        volatile_rels = sorted({rel for rel in dependency_paths(base_report) if mod.volatile_artifact_phase(rel)})
        mutations = mutate_volatile_files(scratch, volatile_rels)
        after = mod.build()
        after_bytes = mod.canon(after)

        # Adversarial future-follower control. A downstream artifact at a path no
        # current rule knows is not allowed to become a byte pin by default. The
        # synthetic row is created only in scratch and only in memory in the
        # dossier being validated; nothing in the committed tree names it as an
        # artifact of record.
        future_rel = "results/future_downstream/follower.json"
        future_path = scratch / future_rel
        future_path.parent.mkdir(parents=True, exist_ok=True)
        future_path.write_text('{"synthetic_future_follower": true}\n')
        future_row = mod.artifact(future_rel, "synthetic future downstream follower")
        future_unpinned_by_default = (
            future_row.get("pinning") == "unclassified_not_byte_pinned"
            and "sha256" not in future_row
            and "bytes" not in future_row
        )
        forged_future_row = dict(future_row)
        forged_future_row["pinning"] = "byte_pinned_stable_input_or_upstream_artifact"
        forged_future_row["sha256"] = mod.sha_path(future_path)
        forged_future_row["bytes"] = future_path.stat().st_size
        future_attack = copy.deepcopy(after)
        future_attack["owner_items"]["huggingface_upload"]["exact_artifacts"].append(forged_future_row)
        future_errors = mod.validate_report(future_attack)
        future_refused = future_unpinned_by_default and any(
            "not classified as a stable pin or volatile follower" in e for e in future_errors
        )

        # Adversarial transcription controls. Inject real regenerated volatile
        # values into semantic fields; the dossier must refuse them even though
        # the artifact rows themselves are well formed.
        plan_now = json.loads((scratch / mod.HF_PLAN).read_text())
        planned_command = next((s.get("command") for s in plan_now.get("steps", []) if s.get("command")), None)
        command_attack = copy.deepcopy(after)
        command_attack["owner_items"]["huggingface_upload"]["consequences"]["adversarial_copied_command"] = planned_command
        command_errors = mod.validate_report(command_attack)
        command_refused = bool(planned_command) and any(
            "transcribes" in e or "volatile transcription" in e for e in command_errors
        )
        manifest_now = json.loads((scratch / mod.ARXIV_MANIFEST).read_text())
        tarball_hash = (manifest_now.get("package") or {}).get("tarball_sha256")
        hash_attack = copy.deepcopy(after)
        hash_attack["owner_items"]["arxiv_submission"]["consequences"]["adversarial_copied_tarball_hash"] = tarball_hash
        hash_errors = mod.validate_report(hash_attack)
        hash_refused = bool(tarball_hash) and any(
            "transcribes" in e or "volatile transcription" in e for e in hash_errors
        )

        stable_control_path = "docs/HF_UPLOAD_RUNBOOK.md"
        with (scratch / stable_control_path).open("a") as fh:
            fh.write("\nstable-input negative control mutation\n")
        stable_after_bytes = mod.canon(mod.build())

        # Semantic evidence is not noise. Flip the not-uploaded state in both
        # volatile HF artifacts after the stable control; the rebuild must move
        # or validation must refuse it. This is the counterweight to the byte
        # fixed point: semantic changes are still evidence changes.
        semantic_mutated = []
        for rel in (mod.HF_PLAN, mod.HF_OFFLINE):
            p = scratch / rel
            data = json.loads(p.read_text())
            if data.get("uploaded") is False:
                data["uploaded"] = True
                semantic_mutated.append(rel)
            p.write_text(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        semantic_after = mod.build()
        semantic_after_bytes = mod.canon(semantic_after)
        semantic_errors = mod.validate_report(semantic_after)
        semantic_moves = semantic_after_bytes != stable_after_bytes or any(
            "not-uploaded" in e for e in semantic_errors
        )
    volatile_fixed = before_bytes == after_bytes
    stable_moves = before_bytes != stable_after_bytes
    mutations["adversarial"] = {
        "future_follower_path": future_rel,
        "future_follower_unpinned_by_default": future_unpinned_by_default,
        "future_follower_forged_pin_refused": future_refused,
        "volatile_command_injection_refused": command_refused,
        "volatile_hash_injection_refused": hash_refused,
        "semantic_uploaded_state_files_mutated": semantic_mutated,
    }
    rows = [
        {
            "id": "closure_volatile_bytes_regenerated",
            "mutated_files": volatile_rels,
            "expected": "dossier bytes identical",
            "holds": volatile_fixed,
            "reading": "source pins, artifact hashes/sizes, remote-observation fields and closure-phase command text may be regenerated without dossier staleness",
        },
        {
            "id": "stable_input_negative_control",
            "mutated_files": [stable_control_path],
            "expected": "dossier bytes differ",
            "holds": stable_moves,
            "reading": "a stable upstream input remains byte-pinned; the rehearsal did not weaken evidence dependency",
        },
        {
            "id": "future_follower_forged_pin_refused",
            "mutated_files": [future_rel],
            "expected": "unclassified future follower is unpinned by default and a forged byte pin is refused",
            "holds": future_refused,
            "reading": "a future downstream artifact cannot silently become a stable input merely by appearing in an exact-artifact row",
        },
        {
            "id": "volatile_command_transcription_refused",
            "mutated_files": [],
            "expected": "copying a regenerated volatile command into semantic dossier fields is refused",
            "holds": command_refused,
            "reading": "closure commands remain references into their current artifacts, not transcriptions",
        },
        {
            "id": "volatile_hash_transcription_refused",
            "mutated_files": [],
            "expected": "copying regenerated volatile hash provenance into semantic dossier fields is refused",
            "holds": hash_refused,
            "reading": "hash, byte, commit and observation provenance cannot re-enter through consequences or prose",
        },
        {
            "id": "semantic_state_mutation_moves_or_fails",
            "mutated_files": semantic_mutated,
            "expected": "a true semantic state change moves the dossier or makes validation fail",
            "holds": semantic_moves,
            "reading": "the fixed-point rule does not teach the dossier to ignore uploaded/not-uploaded evidence",
        },
    ]
    adversarial_ok = future_refused and command_refused and hash_refused and semantic_moves
    ok = volatile_fixed and stable_moves and adversarial_ok and not shape_errors
    return {
        "_schema": FIXEDPOINT_SCHEMA,
        "decision": DEPENDENCY_REPAIR_DECISION,
        "order_hardening_decision": ORDER_HARDENING_DECISION,
        "status": "pass" if ok else "fail",
        "generated_by": SCRIPT,
        "scratch": {
            "kind": "temporary dependency-only copy",
            "committed_tree_mutated": False,
            "path_in_report": None,
            "copied": copied,
        },
        "baseline_scratch_validation_errors": shape_errors,
        "volatile_dependency_policy": VOLATILE_DEPENDENCIES,
        "mutations": mutations,
        "rows": rows,
        "digests": {
            "before_volatile_mutation_sha256": sha_bytes(before_bytes.encode()),
            "after_volatile_mutation_sha256": sha_bytes(after_bytes.encode()),
            "after_stable_control_sha256": sha_bytes(stable_after_bytes.encode()),
            "after_semantic_mutation_sha256": sha_bytes(semantic_after_bytes.encode()),
        },
        "verdict": {
            "volatile_closure_regeneration_is_fixed_point": volatile_fixed,
            "stable_input_negative_control_moves_dossier": stable_moves,
            "future_follower_forged_pin_refused": future_refused,
            "volatile_command_transcription_refused": command_refused,
            "volatile_hash_transcription_refused": hash_refused,
            "semantic_state_mutation_moves_or_fails": semantic_moves,
            "scratch_baseline_validates": not shape_errors,
            "no_owner_decision_written": True,
        },
        "limits": [
            "the rehearsal mutates a dependency-only scratch copy; it does not run the D107 closure order",
            "semantic fields such as uploaded=false, blocker/credential state, verdicts and wording controls are intentionally not mutated away in the positive byte-regeneration row",
            "the semantic mutation row is separate: a changed uploaded/not-uploaded state must move the dossier or fail validation",
            "the synthetic future follower is evidence only about the classification rule; it is not a committed artifact and does not predict any particular future file",
        ],
    }


def validate_fixedpoint(fp: dict[str, Any]) -> list[str]:
    bad = []
    if fp.get("_schema") != FIXEDPOINT_SCHEMA:
        bad.append("fixed-point rehearsal schema is wrong")
    if fp.get("decision") != DEPENDENCY_REPAIR_DECISION:
        bad.append("fixed-point rehearsal decision is not the dependency repair entry")
    if fp.get("order_hardening_decision") != ORDER_HARDENING_DECISION:
        bad.append("fixed-point rehearsal does not name the order-hardening entry")
    rows = {r.get("id"): r for r in fp.get("rows", [])}
    if rows.get("closure_volatile_bytes_regenerated", {}).get("holds") is not True:
        bad.append("volatile closure mutation is not a byte fixed point")
    if rows.get("stable_input_negative_control", {}).get("holds") is not True:
        bad.append("stable-input negative control does not move the dossier")
    for row_id, message in (
        ("future_follower_forged_pin_refused", "a forged future-follower byte pin is not refused"),
        ("volatile_command_transcription_refused", "volatile command transcription is not refused"),
        ("volatile_hash_transcription_refused", "volatile hash transcription is not refused"),
        ("semantic_state_mutation_moves_or_fails", "semantic state mutation neither moves nor fails the dossier"),
    ):
        if rows.get(row_id, {}).get("holds") is not True:
            bad.append(message)
    if fp.get("baseline_scratch_validation_errors"):
        bad.append("the scratch baseline does not validate")
    if fp.get("scratch", {}).get("committed_tree_mutated") is not False:
        bad.append("the rehearsal does not state that the committed tree was unmutated")
    if fp.get("verdict", {}).get("no_owner_decision_written") is not True:
        bad.append("fixed-point rehearsal no-owner-decision boundary is absent")
    if fp.get("status") != "pass":
        bad.append("fixed-point rehearsal status is not pass")
    return bad


def render_fixedpoint(fp: dict[str, Any]) -> str:
    lines = [
        "# Owner dossier fixed-point rehearsal (D244/D262, post hoc)",
        "",
        f"Generated by `{SCRIPT}`. The rehearsal copies only the dossier's dependency files into a temporary scratch tree, mutates volatile closure/release bytes there, and rebuilds. The committed tree is not mutated. No owner decision is written or made.",
        "",
        "| row | expected | holds | reading |",
        "|---|---|---|---|",
    ]
    for row in fp["rows"]:
        lines.append(f"| `{row['id']}` | {row['expected']} | {_yn(row['holds'])} | {row['reading']} |")
    lines += [
        "",
        f"- Scratch baseline validation errors: **{len(fp['baseline_scratch_validation_errors'])}**.",
        f"- Dependency files copied into scratch: **{fp['scratch']['copied']['files']}**.",
        "- The absolute scratch path is deliberately not carried into the committed artifact.",
        "",
        "## Limits",
        "",
    ]
    lines += [f"- {x}" for x in fp["limits"]]
    return "\n".join(lines) + "\n"


# Keys whose scalar values are volatile provenance rather than semantic evidence.
# The scanner below is deliberately value-based: it does not forbid the stable
# artifact pins carried in `exact_artifacts` or `inputs_sha256`, but it refuses
# those same closure/regeneration values when they reappear in owner-item state,
# commands, consequences or rollback prose.
VOLATILE_TRANSCRIPTION_KEYS = {
    "sha256", "hash", "bytes", "commit", "commit_time", "tree", "observed_at",
    "source_commit", "manifest_sha256", "sha256sums_sha256", "tarball_sha256",
    "tarball_bytes", "committed_pdf_sha256", "head_at_info", "head_at_refs",
}


def _collect_volatile_transcription_values(value: Any, out: set[tuple[str, Any]]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            keyed = key in VOLATILE_TRANSCRIPTION_KEYS or key.endswith("_sha256")
            if key == "command" and isinstance(child, str) and len(child) >= 12:
                out.add(("command", child))
            elif keyed and isinstance(child, str) and len(child) >= 12:
                out.add(("string", child))
            elif keyed and isinstance(child, (int, float)) and not isinstance(child, bool) and child > 999:
                out.add(("number", child))
            _collect_volatile_transcription_values(child, out)
    elif isinstance(value, list):
        for child in value:
            _collect_volatile_transcription_values(child, out)


def volatile_transcription_values() -> dict[str, list[tuple[str, Any]]]:
    """High-entropy byte/provenance/command values carried by volatile JSON inputs."""
    out: dict[str, list[tuple[str, Any]]] = {}
    for rel in VOLATILE_DEPENDENCIES:
        if not rel.endswith(".json") or not (ROOT / rel).is_file():
            continue
        try:
            data = load_json(rel)
        except json.JSONDecodeError:
            continue
        values: set[tuple[str, Any]] = set()
        _collect_volatile_transcription_values(data, values)
        if values:
            out[rel] = sorted(values, key=lambda row: (row[0], str(row[1])))
    return out


def _semantic_scalar_values(value: Any, strings: set[str], numbers: set[int | float]) -> None:
    if isinstance(value, dict):
        for child in value.values():
            _semantic_scalar_values(child, strings, numbers)
    elif isinstance(value, list):
        for child in value:
            _semantic_scalar_values(child, strings, numbers)
    elif isinstance(value, str):
        strings.add(value)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        numbers.add(value)


def volatile_transcription_leaks(rep: dict[str, Any]) -> list[str]:
    """Find volatile provenance copied into semantic dossier fields.

    Exact artifact rows are excluded because stable rows are supposed to carry
    byte pins there. Everything else in an owner item is semantic evidence and
    must not become a hidden transcription channel for closure-phase hashes,
    sizes, commit ids, observation times or regenerated command strings.
    """
    items = copy.deepcopy(rep.get("owner_items", {}))
    for item in items.values():
        if isinstance(item, dict):
            item.pop("exact_artifacts", None)
    strings: set[str] = set()
    numbers: set[int | float] = set()
    _semantic_scalar_values(items, strings, numbers)
    leaks = []
    for rel, values in volatile_transcription_values().items():
        kinds = set()
        for kind, value in values:
            if kind == "command" and value in strings:
                kinds.add("command")
            elif kind == "string" and (value in strings or (len(value) >= 32 and any(value in s for s in strings))):
                kinds.add("hash/commit/observation")
            elif kind == "number" and value in numbers:
                kinds.add("byte/count provenance")
        if kinds:
            leaks.append(f"volatile transcription from {rel} appears in semantic dossier fields: {sorted(kinds)}")
    return leaks


def validate_report(rep: dict[str, Any], *, committed: bool = False) -> list[str]:
    bad = []
    if rep.get("_schema") != SCHEMA:
        bad.append("schema is not the dossier schema")
    if rep.get("owner_items_in_order") != ITEM_ORDER:
        bad.append("the seven owner items are not in the registered dossier order")
    items = rep.get("owner_items", {})
    if sorted(items) != sorted(ITEM_ORDER):
        bad.append("owner_items does not hold exactly the seven owner items")
    for item_id in ITEM_ORDER:
        x = items.get(item_id)
        if not isinstance(x, dict):
            bad.append(f"{item_id}: missing")
            continue
        missing = sorted(REQUIRED_ITEM_KEYS - set(x))
        if missing:
            bad.append(f"{item_id}: missing keys {missing}")
            continue
        if x["not_decided"] is not True:
            bad.append(f"{item_id}: not_decided is not true")
        for key in ("exact_artifacts", "pre_execution_commands", "execution_commands", "verification_commands"):
            if not x[key]:
                bad.append(f"{item_id}: {key} is empty")
        if not x["consequences"] or not x["rollback"]:
            bad.append(f"{item_id}: consequences or rollback is empty")
        for row in x["exact_artifacts"]:
            p = ROOT / row["path"]
            expected = row.get("expected", "present")
            if expected == "present" and not p.is_file():
                bad.append(f"{item_id}: artifact {row['path']} is absent")
            if expected.startswith("absent"):
                if p.exists():
                    bad.append(f"{item_id}: artifact/decision file {row['path']} exists")
                if row.get("pinning") != "not_applicable_absent_until_the_owner_decides" or "sha256" in row or "bytes" in row:
                    bad.append(f"{item_id}: absent artifact/decision file {row['path']} is treated as pinnable")
                continue
            phase = volatile_artifact_phase(row["path"])
            if phase is not None:
                if row.get("pinning") != "not_byte_pinned" or row.get("dependency_phase") != phase:
                    bad.append(f"{item_id}: volatile artifact {row['path']} is not marked as an unpinned {phase} dependency")
                if "sha256" in row or "bytes" in row:
                    bad.append(f"{item_id}: volatile artifact {row['path']} carries a byte pin")
            elif not row.get("self_generated"):
                if row["path"] not in PINNED_STABLE_ARTIFACTS:
                    bad.append(
                        f"{item_id}: artifact {row['path']} is not classified as a stable pin or volatile follower"
                    )
                if row.get("pinning") != "byte_pinned_stable_input_or_upstream_artifact":
                    bad.append(f"{item_id}: stable artifact {row['path']} is not marked as an explicit byte pin")
                if "sha256" not in row or "bytes" not in row:
                    bad.append(f"{item_id}: stable artifact {row['path']} is missing its explicit byte pin")
                elif p.is_file() and row.get("sha256") != sha_path(p):
                    bad.append(f"{item_id}: artifact {row['path']} sha256 is not current")
            if "packet_manifest_sha256" in row and row.get("sha256") != row["packet_manifest_sha256"]:
                bad.append(f"{item_id}: artifact {row['path']} does not match its packet manifest pin")
            if "owner_package_pin_sha256" in row and row.get("sha256") != row["owner_package_pin_sha256"]:
                bad.append(f"{item_id}: artifact {row['path']} does not match its seed owner-package pin")
    for rel in OWNER_DECISION_FILES:
        if (ROOT / rel).exists():
            bad.append(f"owner decision file exists in this lane: {rel}")
    if not rep.get("global_state", {}).get("no_owner_decision_file_exists"):
        bad.append("global state does not preserve no-owner-decision")
    for rel, digest in rep.get("inputs_sha256", {}).items():
        p = ROOT / rel
        if not p.is_file():
            bad.append(f"input {rel} is absent")
        elif digest != sha_path(p):
            bad.append(f"input {rel} is stale or mis-hashed")
    pinned_volatile = sorted(rel for rel in rep.get("inputs_sha256", {}) if volatile_artifact_phase(rel) is not None)
    if pinned_volatile:
        bad.append(f"volatile closure/release dependencies are byte-pinned as inputs: {pinned_volatile}")
    bad.extend(volatile_transcription_leaks(rep))
    dep = rep.get("dependency_repair", {})
    if dep.get("decision") != DEPENDENCY_REPAIR_DECISION or dep.get("volatile_dependencies") != VOLATILE_DEPENDENCIES:
        bad.append("dependency repair policy is absent or not the declared volatile-input policy")
    if dep.get("order_hardening_decision") != ORDER_HARDENING_DECISION:
        bad.append("dependency repair policy does not name the order-hardening entry")
    if dep.get("future_follower_default") != "unclassified artifacts are not byte-pinned and validation refuses them until classified":
        bad.append("dependency repair policy does not state the unclassified-follower refusal")
    try:
        plan = load_json(HF_PLAN)
        hf_text = json.dumps(items.get("huggingface_upload", {}), sort_keys=True, ensure_ascii=False)
        forbidden_hf = [
            plan.get("source_commit"), plan.get("manifest_sha256"), plan.get("sha256sums_sha256"),
            (plan.get("remote") or {}).get("sha"), (plan.get("remote") or {}).get("observed_at"),
            *[s.get("command") for s in plan.get("steps", [])],
        ]
        if any(v and str(v) in hf_text for v in forbidden_hf):
            bad.append("Hugging Face item transcribes a volatile source/hash/observation/command field")
        if items["huggingface_upload"]["execution_commands"][0].get("kind") != "closure_phase_command_reference":
            bad.append("Hugging Face execution rows are not closure-phase references")
        manifest = load_json(ARXIV_MANIFEST)
        arx_text = json.dumps(items.get("arxiv_submission", {}), sort_keys=True, ensure_ascii=False)
        forbidden_arxiv = [
            manifest["package"].get("tarball_sha256"), str(manifest["package"].get("tarball_bytes")),
        ]
        if any(v and str(v) in arx_text for v in forbidden_arxiv):
            bad.append("arXiv item transcribes a volatile tarball hash or size field")
        if "verification" in items["arxiv_submission"]["current_state"]:
            bad.append("arXiv item carries the raw manifest verification object rather than its semantic projection")
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        bad.append(f"volatile-dependency validation shape error: {exc}")
    try:
        preg = items["prereg_v3_push"]["current_state"]
        if preg["verdict"] != "no_push" or preg["class"] != "awaiting_owner_decision":
            bad.append("prereg-v3 state is no longer the expected no-push/awaiting-owner state")
        hf = items["huggingface_upload"]["current_state"]
        if hf["uploaded"] is not False or hf["offline_proof_uploaded"] is not False:
            bad.append("Hugging Face artifacts no longer say not-uploaded")
        rb = items["huggingface_upload"]["rollback"]
        if rb["in_envelope_post_publish_commands"] != []:
            bad.append("Hugging Face rollback row invented a post-publish command")
        guard_src = (ROOT / "scripts/hf_readiness.py").read_text()
        for name in rb["scope_control_evidence"]:
            if name not in guard_src:
                bad.append(f"Hugging Face scope-control evidence {name} is not in hf_readiness.py")
        arx = items["arxiv_submission"]["current_state"]
        counts = _phrase_counts()
        if arx["directional_phrase_counts_by_file"] != counts:
            bad.append("arXiv directional phrase counts are not the current files")
        without = load_json(H5_DECOMPOSITION)["contrasts"]["without_surface_form_class"]
        expected_gap = without["decision"] == "not_resolved" and bool(arx["files_holding_directional_phrase"])
        if arx["metadata_wording_gap_present"] is not expected_gap:
            bad.append("arXiv metadata wording gap is miscomputed")
        if arx["metadata_wording_gap_present"] and not any("not cheaper" in s for s in items["arxiv_submission"]["stop_conditions"]):
            bad.append("arXiv stop conditions omit the unresolved-directional-wording stop")
        fp = items["human_fp_adjudication"]["current_state"]
        if fp["decision_present"] or fp["preflight"]["verdict"] != "no_go":
            bad.append("FP adjudication no longer reads as no-go/no-decision")
        if items["human_fp_adjudication"]["rollback"]["controls"].get("no_unguarded_close_or_import") is not True:
            bad.append("FP rollback drill control for unguarded close/import does not hold")
        rev = items["revenue_field_choice"]["current_state"]
        if rev["owner_decision_file_present"] or rev["decided"] or rev["applied_to_this_tree"]:
            bad.append("revenue-field choice no longer reads as undecided/unapplied")
        if rev["decision_in_force"].get("outcome") != "no_adoption":
            bad.append("revenue-field decision in force is not no_adoption")
        seed = items["seed521_choice"]["current_state"]
        if seed["decision_file_exists"] or seed["no_adoption_decision"] is not True:
            bad.append("seed-521 choice no longer reads as no adoption decision")
        if seed["negative_result_preservation"].get("preserved") is not True:
            bad.append("seed-521 negative-result preservation is not true")
        close = items["guarded_close_choice"]["current_state"]
        if close["wired_to_guarded_close"] is not True or close["direct_protocol_close_in_recipe"] is not False:
            bad.append("make fp-close is not wired exactly to the guarded close")
        if "G05" not in (ROOT / GUARD_SCRIPT).read_text():
            bad.append("guarded-close implementation no longer carries the no-rewrite G05 refusal")
    except (KeyError, TypeError) as exc:
        bad.append(f"source-specific validation shape error: {exc}")
    return bad


def check() -> list[str]:
    rep = build()
    fp = fixedpoint_rehearsal()
    bad = validate_report(rep) + validate_fixedpoint(fp)
    if not REPORT.is_file():
        bad.append(f"{REPORT_REL} is absent: run make owner-decision-dossier")
    elif REPORT.read_text() != canon(rep):
        bad.append(f"{REPORT_REL} is not what the script writes now: run make owner-decision-dossier")
    if not DOC.is_file():
        bad.append(f"{DOC_REL} is absent: run make owner-decision-dossier")
    elif DOC.read_text() != render(rep):
        bad.append(f"{DOC_REL} is not the rendering of the dossier: run make owner-decision-dossier")
    if not FIXEDPOINT.is_file():
        bad.append(f"{FIXEDPOINT_REL} is absent: run make owner-decision-dossier")
    elif FIXEDPOINT.read_text() != canon(fp):
        bad.append(f"{FIXEDPOINT_REL} is not what the script writes now: run make owner-decision-dossier")
    if not FIXEDPOINT_DOC.is_file():
        bad.append(f"{FIXEDPOINT_DOC_REL} is absent: run make owner-decision-dossier")
    elif FIXEDPOINT_DOC.read_text() != render_fixedpoint(fp):
        bad.append(f"{FIXEDPOINT_DOC_REL} is not the rendering of the fixed-point rehearsal: run make owner-decision-dossier")
    if not rep["verdict"]["seven_owner_items_present"]:
        bad.append("verdict: seven owner items are not present")
    if not rep["verdict"]["all_items_not_decided"]:
        bad.append("verdict: an item is marked decided")
    if not rep["verdict"]["all_items_have_exact_artifacts_consequences_rollback_and_commands"]:
        bad.append("verdict: an item lacks exact artifacts, consequences, rollback or commands")
    return bad


def verify() -> list[str]:
    if not REPORT.is_file():
        return [f"{REPORT_REL} is absent"]
    try:
        rep = json.loads(REPORT.read_text())
    except json.JSONDecodeError:
        return [f"{REPORT_REL} is not JSON"]
    bad = validate_report(rep, committed=True)
    if not DOC.is_file():
        bad.append(f"{DOC_REL} is absent")
    elif not DOC.read_text().startswith("# Owner decision execution dossier"):
        bad.append(f"{DOC_REL} is not the dossier rendering")
    if not FIXEDPOINT.is_file():
        bad.append(f"{FIXEDPOINT_REL} is absent")
    else:
        try:
            bad += validate_fixedpoint(json.loads(FIXEDPOINT.read_text()))
        except json.JSONDecodeError:
            bad.append(f"{FIXEDPOINT_REL} is not JSON")
    if not FIXEDPOINT_DOC.is_file():
        bad.append(f"{FIXEDPOINT_DOC_REL} is absent")
    elif not FIXEDPOINT_DOC.read_text().startswith("# Owner dossier fixed-point rehearsal"):
        bad.append(f"{FIXEDPOINT_DOC_REL} is not the fixed-point rehearsal rendering")
    return bad


def write() -> None:
    rep = build()
    fp = fixedpoint_rehearsal()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(canon(rep))
    DOC.write_text(render(rep))
    FIXEDPOINT.write_text(canon(fp))
    FIXEDPOINT_DOC.write_text(render_fixedpoint(fp))
    print(f"owner decision dossier: wrote {REPORT_REL}, {DOC_REL}, {FIXEDPOINT_REL} and {FIXEDPOINT_DOC_REL}; no decision made")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", nargs="?", choices=("verify",))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        bad = check()
        for row in bad:
            print(f"owner decision dossier: {row}")
        if not bad:
            print(f"owner decision dossier ({DECISION}): current; seven owner items exact; no decision made")
        return 1 if bad else 0
    if a.cmd == "verify":
        bad = verify()
        for row in bad:
            print(f"owner decision dossier: {row}")
        if not bad:
            print(f"owner decision dossier ({DECISION}): committed record coherent; no decision made")
        return 1 if bad else 0
    write()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
