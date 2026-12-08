"""Machine-readable dependency model for an open release-order CI layer (D295, repaired in D305, D320, D333, D338 and D351).

    uv run python results/ci/release_ci_openlayer_model.py write   # committed model + rendering
    uv run python results/ci/release_ci_openlayer_model.py check   # byte and semantic check
    uv run python results/ci/release_ci_openlayer_model.py probe   # live integration state, stdout only

The wave-21 verifier's release-order finding is precise: the ordering verdict can be
OPEN rather than STALE while the CI layer is still lawfully open. The slot then holds
wave-16 bytes, those bytes are preserved in the wave-16 archive, and wave 17 is still
the one open wave whose fixed-point resume is blocked before its first candidate push.
That state is easy to mishandle in four ways: copy or overwrite receipt bytes as if
they were current validation, treat exact-head evidence as closure, transfer exact-head
evidence across a commit/tree/wave scope it does not have, or treat work on the blocked
wave-17 branch as closure of a later integration wave. D305 additionally separates the
overwrite guard from receipt credit and prevents the probe itself from authorizing a
slot mutation.

This file separates four things that the existing programs already enforce separately:

  - the D107 release-order layers (`scripts/release_ordering.py`);
  - the one-slot receipt transition rule (`results/ci/slot_transition.py`);
  - the resumable fixed-point execution order (`results/ci/closure_fixedpoint.py`); and
  - the pinned wave-17 admission evidence (D285).

`write` commits no state of HEAD: the model is intentionally fixed-point-safe. `probe`
is the live machine-readable view an integrator reads before acting; it writes nothing.
Nothing here closes a wave, replaces a receipt, validates a tree, contacts a remote, or
relaxes the owning gates. The verdict for a release head remains `make release-order`;
the verdict for a wave fixed point remains the fixed-point check.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))

import ci_validate as ci
import closing_record as cr
import closure_fixedpoint as cf
import final_head_export as fx
import final_head_tests as fht
import release_ordering as ro

OUT_DIR = HERE / "release_ci_openlayer"
MODEL_PATH = OUT_DIR / "MODEL.json"
README_PATH = OUT_DIR / "README.md"
SCHEMA = "malha-release-ci-openlayer-dependency-model/6"
PROBE_SCHEMA = "malha-release-ci-openlayer-probe/6"
DECISION = "D351"
LANE = "releaseci-receiptlayer-staleopen-endgame"
W17_ADMISSION = "results/closure_posthoc/w17_execution_resume_admission.json"
TERMINAL_GREEN_BINDING = "results/ci/release_ci_exacthead_green/TERMINAL_GREEN_BINDING.json"
TERMINAL_GREEN_GENERATOR = "scripts/release_ci_exacthead_green_binding.py"
TERMINAL_RED_BINDING = "results/ci/release_ci_exacthead_red/TERMINAL_RED_BINDING.json"
TERMINAL_RED_GENERATOR = "scripts/release_ci_exacthead_red_binding.py"
SLOT_FILES = tuple(f"{ci.CI_DIR}/{Path(p).name}" for p in cf.SLOT_FILES)
RECEIPT_FILES = tuple(ci.RECEIPTS)
HARD_EDGE_TYPES = {"content_dependency", "content_hash_coverage", "execution_order", "permission_precondition"}
EDGE_TYPES = HARD_EDGE_TYPES | {"evidence_input_not_sufficient"}
EDGE_SPECS = (
    ("e_source_index", "source_tree_committed", "release_index_current", "content_dependency",
     "the index layer may name only a committed source tree", "D107"),
    ("e_index_preflight", "release_index_current", "paper_preflight_current", "content_dependency",
     "the preflight quotes the source commit that the indexes name", "D107"),
    ("e_index_cross_gzip", "release_index_current", "cross_gzip_current", "content_dependency",
     "the cross-gzip receipt is measured from the source commit that the indexes name", "D107"),
    ("e_index_offline_proof", "release_index_current", "offline_proof_current", "content_dependency",
     "the offline-proof package section is measured from the source commit that the indexes name", "D156"),
    ("e_preflight_coverage", "paper_preflight_current", "ci_receipts_current", "content_hash_coverage",
     "the preflight is outside results/ci, so the CI receipt content hash covers its bytes", "D080"),
    ("e_cross_gzip_coverage", "cross_gzip_current", "ci_receipts_current", "content_hash_coverage",
     "the cross-gzip evidence is outside results/ci, so the CI receipt content hash covers its bytes", "D080"),
    ("e_offline_proof_coverage", "offline_proof_current", "ci_receipts_current", "content_hash_coverage",
     "the offline-proof evidence is outside results/ci, so the CI receipt content hash covers its bytes", "D080"),
    ("e_downstream_before_receipts", "downstream_release_evidence_current", "ci_receipts_current", "content_hash_coverage",
     "release-derived evidence is outside results/ci and therefore inside the content hash the receipts name", "D280"),
    ("e_push_before_local", "exact_contents_pushed", "local_full_receipt_current", "execution_order",
     "the fixed-point order pushes the exact contents before running the closing local receipt", "D133"),
    ("e_push_before_hosted", "exact_contents_pushed", "hosted_exact_head_observed", "execution_order",
     "hosted exact-head evidence cannot exist before the exact contents are pushed", "D272"),
    ("e_hosted_observation_before_fetch", "hosted_exact_head_observed", "hosted_receipts_atomically_fetched", "execution_order",
     "the completed successful exact-head run is observed before its two artifacts are fetched", "D272"),
    ("e_local_receipt", "local_full_receipt_current", "ci_receipts_current", "execution_order",
     "the local receipt is one of the three receipt slots the CI layer reads", "D080"),
    ("e_hosted_receipts", "hosted_receipts_atomically_fetched", "ci_receipts_current", "execution_order",
     "the exact hosted run supplies both job receipts transactionally", "D272"),
    ("e_wave17_execution_produces_ci", "wave17_fixedpoint_execution", "wave17_ci_receipts_current", "execution_order",
     "when wave 17 is the wave whose order is being walked, its fixed point is what produces current slot receipts for wave 17", "D133"),
    ("e_wave17_receipts_before_wave17_complete", "wave17_ci_receipts_current", "wave17_fixedpoint_complete", "execution_order",
     "wave-17 fixed-point completion includes its own current receipts and does not satisfy another wave's CI layer", "D133"),
    ("e_receipts_before_closure_record", "ci_receipts_current", "release_closure_record_current", "execution_order",
     "the closure record names a tree whose CI layer already holds", "D107"),
    ("e_record_before_release_claim", "release_closure_record_current", "release_order_closed_claim", "execution_order",
     "release-order closure is claimed only from a current closure record and check", "D107"),
    ("e_preserve_satisfies_overwrite_guard", "historical_slot_bytes_preserved", "slot_overwrite_guard", "permission_precondition",
     "archived active bytes may be replaced because the only copy is not destroyed", "D190"),
    ("e_current_run_satisfies_overwrite_guard", "current_run_slot_bytes", "slot_overwrite_guard", "permission_precondition",
     "bytes already belonging to the closing run being continued may be replaced by that run", "D133"),
    ("e_guard_before_slot_transfer", "slot_overwrite_guard", "slot_transfer", "permission_precondition",
     "the runbook's slot-overwrite guard must hold before the active slot changes", "D190"),
    ("e_admission_before_wave17_resume", "wave17_fixedpoint_admission", "wave17_fixedpoint_execution", "permission_precondition",
     "wave-17 receipt production resumes only after the pinned admission gate holds", "D285"),
    ("e_slot_inside_wave17_execution", "slot_transfer", "wave17_fixedpoint_execution", "execution_order",
     "the slot transfer is a step of the wave-17 fixed point, not a manual integration shortcut", "D133/D190"),
    ("e_wave17_exact_evidence_before_wave17_complete", "wave17_exact_head_validation_evidence", "wave17_fixedpoint_complete", "execution_order",
     "the D285 ordered gate owes exact-head validation of the wave-17 closing commit and tree at the later tail step before the tail push", "D285"),
    ("e_execution_before_wave17_complete", "wave17_fixedpoint_execution", "wave17_fixedpoint_complete", "execution_order",
     "fixed-point completion is a state of the executed walk and its checks", "D148"),
    ("e_complete_before_wave17_archive", "wave17_fixedpoint_complete", "wave17_archive_committed", "execution_order",
     "a wave is archived only after its closing record exists in the slot commit", "D190"),
    ("e_archive_before_later_slot_owner", "wave17_archive_committed", "later_wave_slot_ownership", "permission_precondition",
     "one slot serves one wave: the earlier wave is archived before a later wave owns the slot", "D190"),
    ("e_integration_exact_evidence_not_closure", "integration_exact_head_validation_evidence", "release_order_closed_claim", "evidence_input_not_sufficient",
     "integration-head validation is evidence about that exact commit and tree, but it is not sufficient for release-order closure", "D168/D272"),
    ("e_integration_exact_evidence_not_wave17_tail", "integration_exact_head_validation_evidence", "wave17_fixedpoint_complete", "evidence_input_not_sufficient",
     "integration-head validation is not the wave-17 tail-step evidence owed by D285, even when green", "D285/D295"),
    ("e_integration_exact_evidence_not_source_refresh", "integration_exact_head_validation_evidence", "release_index_current", "evidence_input_not_sufficient",
     "integration-head validation is scoped evidence and does not refresh a stale source index or restart the release-order cascade", "D333"),
    ("e_integration_exact_evidence_not_slot_credit", "integration_exact_head_validation_evidence", "ci_receipts_current", "evidence_input_not_sufficient",
     "integration-head validation does not write, satisfy or refresh any active receipt slot", "D333"),
    ("e_terminal_green_exact_evidence_not_slot_credit", "terminal_green_integration_exact_head_validation_evidence", "ci_receipts_current", "evidence_input_not_sufficient",
     "the byte-stored terminal green integration run does not write, satisfy or refresh any active receipt slot", "D338"),
    ("e_terminal_green_exact_evidence_not_closure", "terminal_green_integration_exact_head_validation_evidence", "release_order_closed_claim", "evidence_input_not_sufficient",
     "the byte-stored terminal green integration run is scoped evidence but not release-order closure", "D338"),
    ("e_terminal_green_exact_evidence_not_source_refresh", "terminal_green_integration_exact_head_validation_evidence", "release_index_current", "evidence_input_not_sufficient",
     "the byte-stored terminal green integration run does not refresh a stale source index or restart the release-order cascade", "D338"),
    ("e_terminal_green_exact_evidence_not_wave17_tail", "terminal_green_integration_exact_head_validation_evidence", "wave17_fixedpoint_complete", "evidence_input_not_sufficient",
     "the byte-stored terminal green integration run is not the wave-17 tail-step evidence owed by D285", "D285/D338"),
    ("e_terminal_red_exact_evidence_not_slot_credit", "terminal_red_integration_exact_head_validation_evidence", "ci_receipts_current", "evidence_input_not_sufficient",
     "the byte-stored terminal red integration run is preserved failure evidence and does not write, satisfy or refresh any active receipt slot", "D351"),
    ("e_terminal_red_exact_evidence_not_closure", "terminal_red_integration_exact_head_validation_evidence", "release_order_closed_claim", "evidence_input_not_sufficient",
     "the byte-stored terminal red integration run is scoped failure evidence but not release-order closure", "D351"),
    ("e_terminal_red_exact_evidence_not_source_refresh", "terminal_red_integration_exact_head_validation_evidence", "release_index_current", "evidence_input_not_sufficient",
     "the byte-stored terminal red integration run does not refresh a stale source index or restart the release-order cascade", "D351"),
    ("e_terminal_red_exact_evidence_not_wave17_tail", "terminal_red_integration_exact_head_validation_evidence", "wave17_fixedpoint_complete", "evidence_input_not_sufficient",
     "the byte-stored terminal red integration run is not the wave-17 tail-step evidence owed by D285", "D285/D351"),
    ("e_tracked_export_not_release_closure", "tracked_exact_head_export_evidence", "release_order_closed_claim", "evidence_input_not_sufficient",
     "a tracked exact-head export is scoped historical/transport evidence and is not release-order closure", "D238/D320"),
    ("e_tracked_export_not_wave17_tail", "tracked_exact_head_export_evidence", "wave17_fixedpoint_complete", "evidence_input_not_sufficient",
     "a tracked exact-head export is not the wave-17 tail-step evidence owed by D285, even when green", "D285/D320"),
)
REQUIRED_EDGES = tuple((source, target, typ) for _id, source, target, typ, _meaning, _authority in EDGE_SPECS)
REQUIRED_NON_SUBSTITUTIONS = (
    "wave16_archived_receipts_are_not_current_wave_evidence",
    "wave17_closure_is_not_wave21_closure",
    "exact_head_evidence_is_not_release_closure",
    "green_hosted_evidence_is_not_a_wave_record",
    "red_wave17_evidence_is_failure_evidence",
    "integration_exact_head_evidence_is_not_wave17_tail_evidence",
    "wave17_exact_head_evidence_is_not_integration_head_validation",
    "tracked_exact_head_export_is_not_a_gate_row",
    "exact_head_evidence_does_not_refresh_release_order_source_or_slots",
    "terminal_green_exact_head_evidence_is_scoped_not_slot_or_closure",
    "terminal_red_exact_head_evidence_is_failure_scoped_not_slot_or_closure",
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj: dict) -> str:
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def read_bytes(rel: str) -> bytes:
    return (ROOT / rel).read_bytes()


def read_json(rel: str) -> dict:
    return json.loads(read_bytes(rel))


def git(*args: str, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    if check and p.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout.strip()


def relpath(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


PROGRAM_INPUTS = (
    "scripts/release_ordering.py",
    "scripts/ci_validate.py",
    "results/ci/closure_runbook.py",
    "results/ci/closure_fixedpoint.py",
    "results/ci/slot_transition.py",
    "results/ci/closing_record.py",
    "results/ci/final_head_tests.py",
    "results/ci/final_head_export.py",
    TERMINAL_GREEN_GENERATOR,
    TERMINAL_GREEN_BINDING,
    TERMINAL_RED_GENERATOR,
    TERMINAL_RED_BINDING,
    W17_ADMISSION,
)


def input_hashes() -> dict[str, str]:
    return {rel: sha256(read_bytes(rel)) for rel in PROGRAM_INPUTS}


def open_wave() -> str:
    waves = [w for w, (_directory, ref, _out) in cr.WAVES.items() if ref == "HEAD"]
    if len(waves) != 1:
        raise SystemExit(f"closing_record.py has {len(waves)} open waves, expected one")
    return waves[0]


def node(node_id: str, kind: str, scope: str, meaning: str, evidence: str | None = None) -> dict:
    out = {"id": node_id, "kind": kind, "scope": scope, "meaning": meaning}
    if evidence:
        out["evidence"] = evidence
    return out


def edge(edge_id: str, source: str, target: str, edge_type: str, meaning: str, authority: str) -> dict:
    return {"id": edge_id, "from": source, "to": target, "type": edge_type,
            "meaning": meaning, "authority": authority}


def dependency_nodes() -> list[dict]:
    return [
        node("source_tree_committed", "state", "release_order",
             "every source input is committed; the release indexes may then choose a source commit"),
        node("release_index_current", "artifact_state", "release_order",
             "both release indexes name one source commit and the upload plan is current",
             "scripts/release_ordering.py:index_layer"),
        node("paper_preflight_current", "artifact_state", "release_order",
             "the paper preflight quotes the same source commit",
             "scripts/release_ordering.py:preflight_layer"),
        node("cross_gzip_current", "artifact_state", "release_order",
             "the cross-gzip receipt was measured from that source commit with the builders of the tree",
             "scripts/release_ordering.py:cross_gzip_layer"),
        node("offline_proof_current", "artifact_state", "release_order",
             "the offline-proof package section was measured from that source commit and its own check holds",
             "scripts/release_ordering.py:offline_proof_layer"),
        node("downstream_release_evidence_current", "artifact_state", "release_order",
             "the exactly named release-derived owner/publication evidence is regenerated before CI receipts"),
        node("exact_contents_pushed", "external_state", "ci",
             "the exact contents to be validated are the contents the hosted workflow can run"),
        node("hosted_exact_head_observed", "external_state", "ci",
             "one completed successful hosted run of the exact head is observed"),
        node("local_full_receipt_current", "receipt_state", "ci",
             "the local full-tier receipt is green, clean, current and a fresh run of the open wave"),
        node("hosted_receipts_atomically_fetched", "receipt_state", "ci",
             "both job receipts of the exact hosted run are fetched and validated transactionally"),
        node("ci_receipts_current", "layer_state", "release_order",
             "all three active receipt slots are green, about the validated contents and not moved archived bytes"),
        node("release_closure_record_current", "artifact_state", "release_order",
             "results/ci/RELEASE_CLOSURE.json is the closure record of the same validated contents"),
        node("release_order_closed_claim", "claim", "release_order",
             "the limited claim that the D107 release-order layers hold; not a wave-closure claim"),
        node("historical_slot_bytes_preserved", "guard", "slot",
             "every byte sequence active in the slot is also preserved as tracked historical evidence"),
        node("current_run_slot_bytes", "guard", "slot",
             "active slot bytes are already part of the closing run being continued"),
        node("slot_overwrite_guard", "guard", "slot",
             "each active slot file is archived or belongs to the current closing run in the sense of closure_runbook.slot_problems"),
        node("slot_transfer", "mutation", "slot",
             "the active slot is replaced by the owning runbook/fixed-point step, never by hand"),
        node("wave17_fixedpoint_admission", "external_gate", "wave17",
             "the wave-17 branch advertises the fixed-point candidate or a certified fixed-point descendant",
             W17_ADMISSION),
        node("wave17_fixedpoint_execution", "process", "wave17",
             "the fixed-point walk resumes on the wave-17 branch and produces that wave's receipts"),
        node("wave17_ci_receipts_current", "layer_state", "wave17",
             "the active receipt slots are green, current and fresh for the wave-17 contents being closed"),
        node("wave17_fixedpoint_complete", "state", "wave17",
             "the wave-17 fixed point reaches receipts closure, closing outcome and tail push"),
        node("wave17_archive_committed", "state", "slot",
             "wave-17 slot evidence has been archived byte-for-byte by the slot-transition machinery"),
        node("later_wave_slot_ownership", "permission", "slot",
             "a later wave may own the one active slot only after the earlier open wave is archived"),
        node("wave17_exact_head_validation_evidence", "evidence", "wave17",
             "a full exact-head row of the wave-17 closing commit and tree made at the wave-17 tail step"),
        node("integration_exact_head_validation_evidence", "evidence", "integration",
             "stored exact-head local or hosted validation evidence of an integration head; scoped to that exact commit and tree, never a slot receipt"),
        node("terminal_green_integration_exact_head_validation_evidence", "evidence", "integration",
             "the byte-stored terminal green hosted validation run of the wave-25 integrated head; scoped to that exact commit, tree and content hash, never a slot receipt",
             TERMINAL_GREEN_BINDING),
        node("terminal_red_integration_exact_head_validation_evidence", "evidence", "integration",
             "the byte-stored terminal red hosted validation run of the wave-26 integrated head; scoped failure evidence of that exact commit, tree and content hash, never a slot receipt",
             TERMINAL_RED_BINDING),
        node("tracked_exact_head_export_evidence", "evidence", "integration",
             "a verified tracked final-head export bundle; historical/transport evidence of its subject commit and tree, never a current gate row or slot receipt"),
        node("wave21_wave_closure_claim", "claim", "wave21",
             "a wave-21 wave-closure claim with a registry entry, receipts, record, outcome and fixed-point check"),
    ]


def dependency_edges() -> list[dict]:
    return [edge(*row) for row in EDGE_SPECS]


def non_substitution_rules() -> list[dict]:
    return [
        {"id": "wave16_archived_receipts_are_not_current_wave_evidence",
         "rule": "a byte-identical wave-16 archived receipt in the active slot is historical evidence only",
         "because": "the open wave must produce fresh receipts after the last archive",
         "enforced_by": ["scripts/ci_validate.py:moved_receipt_report", "results/ci/slot_transition.py"]},
        {"id": "wave17_closure_is_not_wave21_closure",
         "rule": "completion of the blocked wave-17 fixed point would close wave 17 only",
         "because": "wave names, branches, ledgers, records and content hashes are distinct",
         "enforced_by": ["results/ci/closing_record.py", "results/ci/closure_fixedpoint.py"]},
        {"id": "exact_head_evidence_is_not_release_closure",
         "rule": "stored exact-head validation rows do not write the active receipt slots or RELEASE_CLOSURE.json",
         "because": "evidence preservation and the D107 closure layer are different artifacts",
         "enforced_by": ["results/ci/final_head_tests.py", "results/ci/final_head_export.py",
                         "scripts/release_ordering.py"]},
        {"id": "green_hosted_evidence_is_not_a_wave_record",
         "rule": "a green run of an integration branch is not the wave's closing record",
         "because": "the record is rendered from the wave's slot receipts and fixed-point outcome",
         "enforced_by": ["results/ci/closing_record.py", "results/ci/closure_endgame.py"]},
        {"id": "integration_exact_head_evidence_is_not_wave17_tail_evidence",
         "rule": "a green exact-head row of an integration head is not the exact-head evidence owed at the wave-17 fixed-point tail",
         "because": "exact-head evidence is scoped to the commit and tree it names; wave-17 tail evidence must be of the wave-17 closing commit and tree in the owning fixed-point context",
         "enforced_by": ["results/ci/final_head_tests.py", "scripts/w17_closure_resume_admission.py"]},
        {"id": "wave17_exact_head_evidence_is_not_integration_head_validation",
         "rule": "wave-17 tail exact-head evidence is not validation of a later integration head",
         "because": "a later integration head has a different commit and usually different contents, and exact-head rows do not transfer across either one",
         "enforced_by": ["results/ci/final_head_tests.py", "scripts/release_ordering.py"]},
        {"id": "tracked_exact_head_export_is_not_a_gate_row",
         "rule": "a verified bundle in results/ci/final_head_local is scoped transport evidence, not a row in the clone-local gate input",
         "because": "final-head rows are written in the git directory for the exact commit before a head is closed; exporting and storing them in a descendant makes them reviewable without making them current evidence of that descendant",
         "enforced_by": ["results/ci/final_head_export.py", "results/ci/final_head_tests.py"]},
        {"id": "exact_head_evidence_does_not_refresh_release_order_source_or_slots",
         "rule": "collecting exact-head evidence may advance scoped evidence while release ordering is stale or open, but it refreshes neither the source index nor any receipt slot",
         "because": "freshness is a content comparison of source and layer artifacts, while exact-head rows are external scoped observations of one commit and tree",
         "enforced_by": ["results/ci/release_ci_openlayer_model.py:release_freshness_advancement",
                         "scripts/release_ordering.py", "scripts/ci_validate.py"]},
        {"id": "terminal_green_exact_head_evidence_is_scoped_not_slot_or_closure",
         "rule": "the terminal green byte-stored hosted run of the wave-25 integrated head is exact scoped evidence only and does not write or credit a slot, refresh source/index state, close release ordering or close a wave",
         "because": "receipt-layer credit is a five-axis property of active slot files, while the terminal green run is external evidence of one exact commit and tree",
         "enforced_by": ["scripts/release_ci_exacthead_green_binding.py", "scripts/release_ordering.py",
                         "results/ci/release_ci_openlayer_model.py"]},
        {"id": "terminal_red_exact_head_evidence_is_failure_scoped_not_slot_or_closure",
         "rule": "the terminal red byte-stored hosted run of the wave-26 integrated head is exact scoped failure evidence only and does not write or credit a slot, refresh source/index state, close release ordering or close a wave",
         "because": "receipt-layer credit is a five-axis property of active slot files, while the terminal red run is external failure evidence of one exact commit and tree; green exact-head evidence would not transfer slots or close a wave by itself either",
         "enforced_by": ["scripts/release_ci_exacthead_red_binding.py", "scripts/release_ordering.py",
                         "results/ci/release_ci_openlayer_model.py"]},
        {"id": "red_wave17_evidence_is_failure_evidence",
         "rule": "stored red wave-17 hosted evidence is preserved failure evidence and validates no candidate",
         "because": "the D285 admission artifact labels it present_as_failure_evidence",
         "enforced_by": ["scripts/w17_closure_resume_admission.py"]},
    ]


def lawful_moves(w17: dict) -> list[dict]:
    first = w17["admission"]["first_unheld_precondition"]
    return [
        {"id": "leave_ci_layer_open_and_report_it",
         "status": "lawful_now",
         "writes": [],
         "runs": ["make release-order"],
         "claim_permitted": "the CI layer is open; exact-head evidence, if any, is evidence only",
         "claim_forbidden": "closure of the release head or of any wave",
         "why": "an open layer is a truthful fixed point when its preconditions are absent"},
        {"id": "integrate_source_and_restart_release_order",
         "status": "lawful_when_source_moves",
         "writes": ["source commits", "release/", "paper/arxiv/PREFLIGHT.json", "docs/PAPER_PREFLIGHT.md",
                    "results/release/hf_cross_gzip.json", "docs/HF_CROSS_GZIP.md",
                    "results/release/hf_offline_proof.json", "docs/HF_OFFLINE_PROOF.md"],
         "runs": ["make release-refresh", "make paper-preflight", "make hf-cross-gzip", "make hf-offline-proof"],
         "claim_permitted": "the named layer is current after its owning check passes",
         "claim_forbidden": "CI receipt currency or closure before the CI layer itself holds",
         "why": "source movement makes the ordering stale and restarts the D107 order at the index"},
        {"id": "collect_exact_head_validation_without_slot_transfer",
         "status": "lawful_evidence_advancement",
         "evidence_scope": "the exact commit and tree named by each row; nothing broader",
         "writes": ["<git dir>/final-head-tests/<commit>.jsonl (local rows, untracked)",
                    "<git dir>/final-head-export/ (exported bundles, untracked)",
                    "results/ci/final_head_local/<commit>/<bundle-hash>.json (only through final-head-export-store)"],
         "runs": ["make final-head-tests-run", "make final-head-tests-observe",
                  "make final-head-export OUT=<file>", "make final-head-export-store BUNDLE=<file>"],
         "does_not_write": list(SLOT_FILES) + ["results/ci/RELEASE_CLOSURE.json"],
         "slot_transfer_required": False,
         "closure_effect": "none",
         "claim_permitted": "the exact head was or was not validated in the stored row",
         "claim_forbidden": "release-order closure, wave closure, currency of the active receipt slot, or wave-17 tail evidence unless the row is of the wave-17 closing commit and tree in that owning fixed-point context",
         "why": "final-head evidence can advance while the one slot remains owned by the open wave, and its scope is exact rather than transferable"},
        {"id": "resume_wave17_fixedpoint_closure",
         "status": "blocked_now",
         "blocked_by": first,
         "branch": w17["wave_branch"],
         "writes": ["results/ci/walks/w17.jsonl", "results/ci/W17_CLOSING.md",
                    "results/ci/W17_CLOSING_OUTCOME.md", *SLOT_FILES],
         "runs": ["make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=<session>"],
         "claim_permitted": "wave-17 fixed-point progress after the admission gate holds",
         "claim_forbidden": "wave-21 closure or validation of another integration head",
         "why": "the pinned D285 artifact blocks resume before the first candidate push"},
        {"id": "transfer_active_slot",
         "status": "not_lawful_now",
         "preconditions_all": ["slot_overwrite_guard", "wave17_fixedpoint_admission",
                                "owning fixed-point slot step"],
         "slot_overwrite_guard_any_of": ["historical_slot_bytes_preserved", "current_run_slot_bytes"],
         "probe_can_authorize": False,
         "writes": list(SLOT_FILES),
         "claim_permitted": "the bytes now in the slot are the output of the open wave's current run",
         "claim_forbidden": "copying archived bytes forward, hand-editing a content hash, deleting the archive, or treating the probe's preservation/admission reading as the owning fixed-point step",
         "why": "preservation and admission are necessary but not sufficient; only the owning wave's admitted fixed-point slot step may transfer the slot, and a live probe cannot see or authorize that execution context"},
        {"id": "archive_wave17_and_hand_over_slot",
         "status": "blocked_now",
         "blocked_by": "wave17_fixedpoint_execution incomplete",
         "writes": ["results/ci/w17/", "results/ci/slot_transition/TRANSITION.json"],
         "runs": ["uv run python results/ci/slot_transition.py archive --wave w17"],
         "claim_permitted": "wave-17 historical evidence is archived",
         "claim_forbidden": "closure or validation of a later wave by the act of archiving wave 17",
         "why": "only after this hand-over can a later wave lawfully own the one slot"},
        {"id": "claim_wave21_wave_closure",
         "status": "forbidden_in_this_tree",
         "writes": [],
         "missing": ["a closing_record.py registry entry for w21",
                     "wave21 slot ownership after earlier waves are archived",
                     "green current wave21 slot receipts",
                     "W21_CLOSING.md and W21_CLOSING_OUTCOME.md",
                     "a passing wave21 fixed-point check"],
         "claim_permitted": "nothing",
         "claim_forbidden": "wave-21 closure",
         "why": "none of the artifacts that could constitute that claim exists, and no other evidence substitutes for them"},
    ]


def exact_head_evidence_semantics() -> dict:
    """Scope rules for exact-head rows. They deliberately do not name a count or outcome."""
    return {
        "identity_keys_required": ["commit", "tree", "source", "full", "verdict"],
        "scope": "one exact commit and one exact tree, for the test-tier evidence the row records",
        "row_storage": "gate-input rows are in the clone's git directory and are not themselves committed evidence",
        "tracked_export_store": {
            "path": "results/ci/final_head_local",
            "meaning": ("content-addressed committed transport copies of exact-head row bundles, "
                         "verified for internal consistency and commit/tree binding by final_head_export.py"),
            "may_support": "scoped historical or transport statements about the subject commit and tree named inside the bundle",
            "may_not_substitute_for": ["a clone-local gate-input row of HEAD", "active slot receipts",
                                        "RELEASE_CLOSURE.json", "wave-17 tail exact-head evidence",
                                        "validation of any descendant head", "wave closure"],
            "gate_effect": "none: final_head_tests.py gate reads only rows in the git directory of the clone where the gate runs",
            "red_row_semantics": "a consistent red bundle is preserved failure evidence; storing it neither validates nor closes anything",
        },
        "portability_by_source": {
            "local": "machine-local and self-reported; it cannot be reread from a hosted run",
            "hosted": "machine-local as a file, but naming a hosted run whose artifacts can be fetched again",
        },
        "kinds": {
            "integration_final_head": {
                "may_support": "a statement that this exact integration commit's recorded test-tier row was green or red",
                "may_not_substitute_for": ["active slot receipts", "RELEASE_CLOSURE.json",
                                          "wave-17 tail exact-head evidence", "wave closure"],
            },
            "wave17_fixedpoint_tail": {
                "requires_beyond_a_row": ["the wave-17 closing commit and tree",
                                           "the owning admitted wave-17 fixed-point tail context"],
                "may_support": "the D285 tail gate only when both scope and context are wave 17's",
                "may_not_substitute_for": ["validation of a later integration head",
                                            "slot receipts of any wave", "wave closure by itself"],
            },
        },
        "transfer_rule": "no exact-head row transfers to another commit, another tree, another wave or the active slot",
    }


def receipt_slot_credit_semantics() -> dict:
    """The independent axes a slot receipt must satisfy before the CI layer can credit it."""
    return {
        "credit_requires_all": [
            "content_fresh_for_current_contents",
            "green_clean_complete_for_its_recorded_run",
            "open_wave_provenance",
            "run_not_before_last_archive",
            "not_byte_identical_to_stored_evidence",
        ],
        "axes": {
            "content_fresh_for_current_contents": "the receipt names the content hash the release-order CI layer is judging",
            "green_clean_complete_for_its_recorded_run": "its steps and tests passed and the tree was clean before and after that recorded run",
            "open_wave_provenance": "the bytes are a candidate of the open wave rather than moved stored evidence",
            "run_not_before_last_archive": "the run commit holds the last wave archive as the current tree does",
            "not_byte_identical_to_stored_evidence": "the blob is not a byte copy of archived or otherwise stored receipt evidence",
        },
        "overwrite_guard_is_separate": True,
        "overwrite_guard_meaning": "permission not to destroy the only copy or interrupt foreign bytes; it says nothing about greenness, freshness, provenance or validation",
        "exact_head_rows_do_not_write_or_satisfy_a_slot": True,
        "all_three_receipts_required": True,
    }


def open_layer_freshness_advancement_semantics() -> dict:
    """Fixed semantics for the live freshness/advancement reading (D333)."""
    return {
        "status_derivation": "derived from scripts/release_ordering.py status; never an independent release verdict",
        "verdict_readings": {
            "broken": "the index layer cannot establish a comparable source commit; repair the index layer first",
            "stale": ("source paths differ from the indexed source commit; advancement restarts at the index. "
                      "Unheld lower layers are diagnostics about artifacts of the old contents, not the next closure step"),
            "open": ("the source is fresh; the first unheld layer is the next layer to advance. "
                     "Later artifacts do not substitute for that layer"),
            "closed": "all ordered layers and the clean-worktree condition hold for the contents being read",
        },
        "advancement_rules": [
            "source movement makes the verdict stale and restarts the ordered cascade at the index",
            "when the source is fresh, only the first unheld layer is the next closure layer",
            "a stale ci receipt may expose provenance, redness or content mismatch, but repairing it cannot jump ahead of source/index freshness",
            "exact-head evidence may advance in parallel as scoped evidence while the release order is stale or open",
            "exact-head evidence changes no source freshness, index freshness, layer hold, slot receipt credit or closure state",
            "red exact-head rows remain visible failure evidence; moved or archived receipt bytes remain non-evidence for the open wave",
        ],
        "exact_head_parallel_advancement": {
            "lawful_as_scoped_evidence_when_release_order_not_closed": True,
            "requires_slot_transfer": False,
            "refreshes_source_or_index": False,
            "writes_or_credits_slot_receipts": False,
            "closes_release_order_or_any_wave": False,
        },
    }


def release_freshness_advancement(status: dict) -> dict:
    """The live exact freshness/advancement reading derived from release-order status.

    This separates two facts that the one-word verdict compresses: whether source
    freshness forces a restart at the index, and which lower layer is merely observed
    not to hold. It assigns no receipt credit and no exact-head evidence effect.
    """
    layers = list(status.get("layers") or [])
    unheld = [r.get("layer") for r in layers if not r.get("holds")]
    first_unheld = unheld[0] if unheld else None
    verdict = status.get("verdict")
    if verdict == "broken":
        state = "broken_index_layer"
        blocker = {"kind": "layer", "layer": "index"}
        source_fresh = None
    elif verdict == "stale":
        state = "stale_source_restart_at_index"
        blocker = {"kind": "source_freshness", "layer": "index"}
        source_fresh = False
    elif first_unheld:
        state = f"open_at_{first_unheld}"
        blocker = {"kind": "layer", "layer": first_unheld}
        source_fresh = True
    elif verdict == "open":
        state = "open_uncommitted_worktree"
        blocker = {"kind": "uncommitted_worktree", "layer": None}
        source_fresh = True
    elif verdict == "closed":
        state = "closed"
        blocker = None
        source_fresh = True
    else:
        state = "unknown"
        blocker = None
        source_fresh = None
    ci_open = any(r.get("layer") == "ci" and not r.get("holds") for r in layers)
    return {
        "state": state,
        "release_order_verdict": verdict,
        "release_order_next_step": status.get("next_step"),
        "source_fresh": source_fresh,
        "source_paths_changed_count": len(status.get("source_paths_changed_since") or []),
        "advancement_blocker": blocker,
        "first_unheld_layer": first_unheld,
        "unheld_layers": unheld,
        "ci_layer_open": ci_open,
        "ci_layer_reading_when_source_stale": (
            "diagnostic_only_not_next_closure_step" if verdict == "stale" and ci_open else
            "not_applicable"),
        "exact_head_parallel_advancement": {
            "lawful_as_scoped_evidence_when_release_order_not_closed": verdict in {"stale", "open"},
            "requires_slot_transfer": False,
            "refreshes_source_or_index": False,
            "writes_or_credits_slot_receipts": False,
            "closes_release_order_or_any_wave": False,
        },
        "boundary": ("this reading orders freshness and advancement only; red rows remain failure evidence "
                     "and moved or archived bytes remain non-evidence for the open wave"),
    }


def terminal_green_model_fact() -> dict:
    """The committed terminal-green binding as fixed model input, with its non-transfer effects."""
    binding = read_json(TERMINAL_GREEN_BINDING)
    run = binding.get("run") or {}
    diag = binding.get("receipt_openlayer_diagnosis") or {}
    return {
        "artifact": TERMINAL_GREEN_BINDING,
        "artifact_sha256": sha256(read_bytes(TERMINAL_GREEN_BINDING)),
        "generator": TERMINAL_GREEN_GENERATOR,
        "generator_sha256": sha256(read_bytes(TERMINAL_GREEN_GENERATOR)),
        "run_id": run.get("id"),
        "subject_commit": run.get("commit"),
        "subject_branch_at_observation": run.get("branch"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "content_tree_sha256_at_subject_commit": binding.get("content_tree_sha256_at_subject_commit"),
        "scope": "the exact subject commit, tree and content hash named by the binding only",
        "active_slot_write_effect": "none",
        "active_slot_credit_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave_closure_effect": "none",
        "wave17_tail_effect": "not_wave17_tail_evidence",
        "source_or_index_refresh_effect": "none",
        "slot_receipt_credit_still_requires_all": list(diag.get("slot_receipt_credit_still_requires_all") or []),
        "binding_counts_as": dict(binding.get("counts_as") or {}),
        "binding_receipt_openlayer_diagnosis": {
            key: diag.get(key) for key in (
                "terminal_green_exact_head_evidence_present_for_subject_commit",
                "active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence",
            )
        },
        "lawful_repair_performed": "byte-stored evidence binding and machine-readable non-transfer semantics only",
    }


def terminal_red_model_fact() -> dict:
    """The committed terminal-red binding as fixed model input, with failure evidence preserved."""
    binding = read_json(TERMINAL_RED_BINDING)
    run = binding.get("run") or {}
    diag = binding.get("receipt_openlayer_diagnosis") or {}
    completeness = binding.get("receipt_tier_completeness") or {}
    return {
        "artifact": TERMINAL_RED_BINDING,
        "artifact_sha256": sha256(read_bytes(TERMINAL_RED_BINDING)),
        "generator": TERMINAL_RED_GENERATOR,
        "generator_sha256": sha256(read_bytes(TERMINAL_RED_GENERATOR)),
        "run_id": run.get("id"),
        "subject_commit": run.get("commit"),
        "subject_branch_at_observation": run.get("branch"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "failing_test_count": len(binding.get("failing_tests") or []),
        "steps_not_passed": list(binding.get("steps_not_passed") or []),
        "content_tree_sha256_at_subject_commit": binding.get("content_tree_sha256_at_subject_commit"),
        "full_receipt_stored": completeness.get("full_receipt_stored"),
        "extended_receipt_stored": completeness.get("extended_receipt_stored"),
        "extended_tier_project_validation_evidence_present": completeness.get(
            "extended_tier_project_validation_evidence_present_in_this_binding"),
        "scope": "the exact subject commit, tree and content hash named by the binding only",
        "active_slot_write_effect": "none",
        "active_slot_credit_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave_closure_effect": "none",
        "wave17_tail_effect": "not_wave17_tail_evidence",
        "source_or_index_refresh_effect": "none",
        "green_exact_head_validation_would_not_transfer_slots_or_close_a_wave": diag.get(
            "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave"),
        "slot_receipt_credit_still_requires_all": list(diag.get("slot_receipt_credit_still_requires_all") or []),
        "binding_counts_as": dict(binding.get("counts_as") or {}),
        "binding_receipt_openlayer_diagnosis": {
            key: diag.get(key) for key in (
                "terminal_red_exact_head_evidence_present_for_subject_commit",
                "green_exact_head_evidence_present_for_subject_commit",
                "active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence",
                "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave",
            )
        },
        "lawful_repair_performed": "byte-stored negative-evidence binding and machine-readable non-transfer semantics only",
    }


def build_model() -> dict:
    w17 = read_json(W17_ADMISSION)
    ow = open_wave()
    layers = [{"name": name, "path_prefixes": list(prefixes), "exact_paths": list(exact),
               "written_by": step, "may_name": may}
              for name, prefixes, exact, step, may in ro.LAYERS]
    nodes = dependency_nodes()
    edges = dependency_edges()
    model = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_artifact": True,
        "depends_on_head": False,
        "purpose": ("exact machine-readable ordering and dependency boundary for advancing an integration "
                    "while the release-order CI layer is lawfully open"),
        "generated_by": {"path": relpath(Path(__file__).resolve()), "sha256": sha256(Path(__file__).read_bytes())},
        "semantic_inputs_sha256": input_hashes(),
        "release_order": {
            "authority_command": "make release-order",
            "status_json_command": "uv run python scripts/release_ordering.py status --json <path>",
            "layers": layers,
            "downstream_evidence_paths": list(ro.PROOF_DOWNSTREAM),
            "downstream_evidence_semantics": ("not source and not a D107 layer; regenerate after the proof "
                                               "layer and before CI receipts because the receipt content hash covers it"),
            "preflight_and_cross_gzip_may_be_swapped": True,
            "ci_layer_receipts": list(RECEIPT_FILES),
        },
        "one_slot_contract": {
            "slot_files": list(SLOT_FILES),
            "receipt_files": list(RECEIPT_FILES),
            "open_wave": ow,
            "open_wave_branch": cr.branch_of(ow),
            "open_wave_record": f"results/ci/{ow.upper()}_CLOSING.md",
            "waves_closed_by_earlier_order": dict(cr.CLOSED_BY_EARLIER_ORDER),
            "rule": ("one active slot serves one wave; archived bytes are immutable historical evidence, "
                     "never fresh evidence of the open wave"),
            "replacement_rule": ("the active slot may change only through the owning runbook/fixed-point step "
                                  "when closure_runbook.slot_problems permits every replaced file: its bytes are "
                                  "archived, or they already belong to the closing run being continued"),
            "overwrite_guard_any_of": ["historical_slot_bytes_preserved", "current_run_slot_bytes"],
        },
        "exact_head_evidence_semantics": exact_head_evidence_semantics(),
        "terminal_green_exact_head_evidence": terminal_green_model_fact(),
        "terminal_red_exact_head_evidence": terminal_red_model_fact(),
        "receipt_slot_credit_semantics": receipt_slot_credit_semantics(),
        "open_layer_freshness_advancement_semantics": open_layer_freshness_advancement_semantics(),
        "wave17_evidence": {
            "artifact": W17_ADMISSION,
            "artifact_sha256": sha256(read_bytes(W17_ADMISSION)),
            "wave": w17["wave"],
            "wave_branch": w17["wave_branch"],
            "candidate_commit": w17["candidate_commit"],
            "red_open_head": w17["red_open_head"],
            "admission": dict(w17["admission"]),
            "receipts_closed_rows": w17["facts"]["ledger"]["receipts_closed_rows"],
            "slot_files_at_candidate": w17["facts"]["slot_files_at_candidate"],
            "downstream_closure_completion_evidence": w17["facts"]["downstream_closure_completion_evidence"],
            "non_claims": list(w17["non_claims"]),
        },
        "dependency_model": {
            "nodes": nodes,
            "edges": edges,
            "hard_edge_types": sorted(HARD_EDGE_TYPES),
            "fixedpoint_execution_order": list(cf.ORDER),
            "fixedpoint_order_scope": ("the serialization the resumable fixed point uses; it is stricter than "
                                       "the conceptual partial order where D107 says preflight and cross-gzip may swap"),
        },
        "non_substitution_rules": non_substitution_rules(),
        "lawful_integration_moves": lawful_moves(w17),
        "claim_boundaries": {
            "release_order_closed_claim": {
                "currently_asserted_by_this_model": False,
                "requires_terminal_artifacts": list(RECEIPT_FILES) + ["results/ci/RELEASE_CLOSURE.json"],
                "authority": "make release-order and make release-closure-check at the intended head",
                "not_satisfied_by": ["exact-head stored evidence alone", "a green unrelated hosted run",
                                      "wave16 archived receipts", "wave17 fixed-point progress"],
            },
            "wave21_closure_claim": {
                "currently_supported": False,
                "missing": ["closing_record.py registry entry for w21",
                            "lawful wave21 ownership of the one slot",
                            "green current wave21 slot receipts",
                            "results/ci/W21_CLOSING.md",
                            "results/ci/W21_CLOSING_OUTCOME.md",
                            "passing wave21 fixed-point check"],
                "not_implied_by": ["release_order OPEN", "release_order closed",
                                    "exact-head validation evidence", "wave17 closure",
                                    "green integration-branch hosted evidence"],
            },
            "historical_receipts": {
                "overwrite_forbidden_when": "the active bytes are the only tracked copy",
                "copy_forward_forbidden_even_when": "the same bytes exist in an archive",
                "archive_rewrite_forbidden": True,
            },
        },
        "negative_controls": [
            {"id": "remove_preservation_precondition", "expected": "model invalid"},
            {"id": "permit_wave21_closure_claim", "expected": "model invalid"},
            {"id": "substitute_wave17_closure_for_wave21", "expected": "model invalid"},
            {"id": "drop_exact_evidence_not_sufficient_edge", "expected": "model invalid"},
            {"id": "cycle_hard_dependencies", "expected": "model invalid"},
        ],
    }
    return model


def topological_problems(nodes: list[dict], edges: list[dict]) -> list[str]:
    ids = {n["id"] for n in nodes}
    bad = []
    for e in edges:
        if e["type"] not in EDGE_TYPES:
            bad.append(f"edge {e['id']} has unknown type {e['type']!r}")
        for end in ("from", "to"):
            if e[end] not in ids:
                bad.append(f"edge {e['id']} names missing node {e[end]!r}")
    hard = {n["id"]: [] for n in nodes}
    for e in edges:
        if e["type"] in HARD_EDGE_TYPES and e["from"] in hard and e["to"] in hard:
            hard[e["from"]].append(e["to"])
    seen, stack = set(), set()

    def visit(n: str) -> bool:
        if n in stack:
            return False
        if n in seen:
            return True
        stack.add(n)
        for m in hard.get(n, []):
            if not visit(m):
                return False
        stack.remove(n)
        seen.add(n)
        return True

    for n in hard:
        if n not in seen and not visit(n):
            bad.append("hard dependency edges have a cycle")
            break
    return bad


def model_problems(model: dict) -> list[str]:
    bad = []
    if model.get("schema") != SCHEMA:
        bad.append("schema mismatch")
    if model.get("decision") != DECISION:
        bad.append("decision mismatch")
    nodes = model.get("dependency_model", {}).get("nodes", [])
    edges = model.get("dependency_model", {}).get("edges", [])
    ids = [n.get("id") for n in nodes]
    if len(ids) != len(set(ids)):
        bad.append("duplicate node id")
    for needed_node in ("wave17_exact_head_validation_evidence", "integration_exact_head_validation_evidence"):
        if needed_node not in ids:
            bad.append(f"missing exact-evidence scope node {needed_node}")
    bad += topological_problems(nodes, edges)
    have = {(e.get("from"), e.get("to"), e.get("type")) for e in edges}
    for source, target, typ in REQUIRED_EDGES:
        if (source, target, typ) not in have:
            bad.append(f"missing required edge {source}->{target} ({typ})")
    rules = {r.get("id") for r in model.get("non_substitution_rules", [])}
    for rule in REQUIRED_NON_SUBSTITUTIONS:
        if rule not in rules:
            bad.append(f"missing non-substitution rule {rule}")
    closure = model.get("claim_boundaries", {}).get("wave21_closure_claim", {})
    if closure.get("currently_supported") is not False:
        bad.append("the wave-21 closure claim is not forbidden")
    if closure.get("not_implied_by") == []:
        bad.append("the wave-21 non-implication list is empty")
    moves = model.get("lawful_integration_moves", [])
    by_id = {m.get("id"): m for m in moves}
    if by_id.get("claim_wave21_wave_closure", {}).get("status") != "forbidden_in_this_tree":
        bad.append("the wave-21 closure move is not forbidden_in_this_tree")
    transfer = by_id.get("transfer_active_slot", {})
    for needed in ("slot_overwrite_guard", "wave17_fixedpoint_admission", "owning fixed-point slot step"):
        if needed not in transfer.get("preconditions_all", []):
            bad.append(f"slot transfer lacks precondition {needed}")
    if transfer.get("probe_can_authorize") is not False:
        bad.append("the probe is allowed to authorize slot transfer")
    for alternative in ("historical_slot_bytes_preserved", "current_run_slot_bytes"):
        if alternative not in transfer.get("slot_overwrite_guard_any_of", []):
            bad.append(f"slot transfer lacks overwrite-guard alternative {alternative}")
    w17 = read_json(W17_ADMISSION)
    recorded = model.get("wave17_evidence", {})
    if recorded.get("admission") != w17.get("admission"):
        bad.append("the model's wave-17 admission block is not the pinned artifact's")
    if recorded.get("artifact_sha256") != sha256(read_bytes(W17_ADMISSION)):
        bad.append("the wave-17 admission hash binding moved")
    if model.get("one_slot_contract", {}).get("open_wave") != open_wave():
        bad.append("the model's open wave is not closing_record.py's")
    want_layers = [(n, tuple(p), tuple(x), s, m) for n, p, x, s, m in ro.LAYERS]
    got_layers = [(r.get("name"), tuple(r.get("path_prefixes", ())), tuple(r.get("exact_paths", ())),
                   r.get("written_by"), r.get("may_name"))
                  for r in model.get("release_order", {}).get("layers", [])]
    if got_layers != want_layers:
        bad.append("the release-order layers are not release_ordering.py's")
    if model.get("dependency_model", {}).get("fixedpoint_execution_order") != list(cf.ORDER):
        bad.append("the fixed-point execution order is not closure_fixedpoint.py's")
    terminal = model.get("terminal_green_exact_head_evidence", {})
    if terminal != terminal_green_model_fact():
        bad.append("the terminal-green exact-head binding block is not the committed artifact's current rendering")
    if terminal.get("verdict") != "green" or terminal.get("tests_verdict") != "green":
        bad.append("the terminal-green exact-head binding is not green")
    for key in ("active_slot_write_effect", "active_slot_credit_effect"):
        if terminal.get(key) != "none":
            bad.append(f"terminal-green exact-head evidence is allowed slot effect through {key}")
    if terminal.get("release_order_closure_effect") != "none_by_itself":
        bad.append("terminal-green exact-head evidence is allowed release-order closure effect")
    if terminal.get("wave_closure_effect") != "none":
        bad.append("terminal-green exact-head evidence is allowed wave-closure effect")
    if terminal.get("source_or_index_refresh_effect") != "none":
        bad.append("terminal-green exact-head evidence is allowed source or index refresh effect")
    if len(terminal.get("slot_receipt_credit_still_requires_all", [])) != 5:
        bad.append("terminal-green semantics do not preserve the five-axis slot-credit contract")
    counts = terminal.get("binding_counts_as") or {}
    for key in ("active_slot_receipt", "slot_transfer", "release_order_closure", "wave_closure",
                "wave17_tail_evidence", "validation_of_any_descendant_or_other_commit",
                "third_party_or_independent_reproduction"):
        if counts.get(key) is not False:
            bad.append(f"terminal-green binding counts as forbidden evidence through {key}")
    bound_diag = terminal.get("binding_receipt_openlayer_diagnosis") or {}
    if bound_diag.get("terminal_green_exact_head_evidence_present_for_subject_commit") is not True:
        bad.append("terminal-green binding does not record the scoped evidence as present")
    for key in ("active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence"):
        if bound_diag.get(key) is not False:
            bad.append(f"terminal-green binding diagnosis permits forbidden effect {key}")
    red = model.get("terminal_red_exact_head_evidence", {})
    if red != terminal_red_model_fact():
        bad.append("the terminal-red exact-head binding block is not the committed artifact's current rendering")
    if red.get("verdict") != "red" or red.get("tests_verdict") != "red":
        bad.append("the terminal-red exact-head binding is not red")
    if not red.get("failing_test_count"):
        bad.append("the terminal-red exact-head binding records no failing tests")
    if red.get("full_receipt_stored") is not True or red.get("extended_receipt_stored") is not False:
        bad.append("the terminal-red exact-head binding does not preserve full-present/extended-absent receipt evidence")
    if red.get("extended_tier_project_validation_evidence_present") is not False:
        bad.append("the absent extended-tier validation evidence is not kept absent")
    for key in ("active_slot_write_effect", "active_slot_credit_effect"):
        if red.get(key) != "none":
            bad.append(f"terminal-red exact-head evidence is allowed slot effect through {key}")
    if red.get("release_order_closure_effect") != "none_by_itself":
        bad.append("terminal-red exact-head evidence is allowed release-order closure effect")
    if red.get("wave_closure_effect") != "none":
        bad.append("terminal-red exact-head evidence is allowed wave-closure effect")
    if red.get("source_or_index_refresh_effect") != "none":
        bad.append("terminal-red exact-head evidence is allowed source or index refresh effect")
    if red.get("green_exact_head_validation_would_not_transfer_slots_or_close_a_wave") is not True:
        bad.append("the model does not preserve that even green exact-head validation would not transfer slots or close a wave")
    if len(red.get("slot_receipt_credit_still_requires_all", [])) != 5:
        bad.append("terminal-red semantics do not preserve the five-axis slot-credit contract")
    red_counts = red.get("binding_counts_as") or {}
    for key in ("green_validation_evidence_at_subject_commit", "extended_tier_project_validation_evidence",
                "active_slot_receipt", "slot_transfer", "release_order_closure", "wave_closure",
                "wave17_tail_evidence", "validation_of_any_descendant_or_other_commit",
                "third_party_or_independent_reproduction"):
        if red_counts.get(key) is not False:
            bad.append(f"terminal-red binding counts as forbidden evidence through {key}")
    red_diag = red.get("binding_receipt_openlayer_diagnosis") or {}
    for key in ("terminal_red_exact_head_evidence_present_for_subject_commit",
                "green_exact_head_validation_would_not_by_itself_transfer_slots_or_close_a_wave"):
        if red_diag.get(key) is not True:
            bad.append(f"terminal-red binding diagnosis does not keep {key} true")
    for key in ("green_exact_head_evidence_present_for_subject_commit",
                "active_receipt_slots_written_by_this_evidence",
                "active_receipt_slots_credited_by_this_evidence",
                "release_ordering_ci_layer_satisfied_by_this_evidence",
                "release_ordering_closure_satisfied_by_this_evidence",
                "wave_closed_by_this_evidence",
                "source_or_index_refreshed_by_this_evidence",
                "wave17_tail_evidence_satisfied_by_this_evidence"):
        if red_diag.get(key) is not False:
            bad.append(f"terminal-red binding diagnosis permits forbidden effect {key}")
    exact_sem = model.get("exact_head_evidence_semantics", {})
    if exact_sem.get("transfer_rule") != "no exact-head row transfers to another commit, another tree, another wave or the active slot":
        bad.append("the exact-head non-transfer rule is absent or weakened")
    kinds = exact_sem.get("kinds", {})
    if "wave-17 tail exact-head evidence" not in kinds.get("integration_final_head", {}).get("may_not_substitute_for", []):
        bad.append("integration exact-head evidence is not barred from wave-17 tail substitution")
    tracked = exact_sem.get("tracked_export_store", {})
    if not str(tracked.get("gate_effect", "")).startswith("none:"):
        bad.append("tracked exact-head exports are not barred from gate-input effect")
    if "active slot receipts" not in tracked.get("may_not_substitute_for", []):
        bad.append("tracked exact-head exports are not barred from slot substitution")
    receipt_sem = model.get("receipt_slot_credit_semantics", {})
    if receipt_sem.get("overwrite_guard_is_separate") is not True:
        bad.append("the overwrite guard is not separate from receipt credit")
    if receipt_sem.get("exact_head_rows_do_not_write_or_satisfy_a_slot") is not True:
        bad.append("exact-head rows are not barred from slot credit")
    if len(receipt_sem.get("credit_requires_all", [])) != 5:
        bad.append("the receipt-credit axis list is not the five-axis contract")
    fresh_sem = model.get("open_layer_freshness_advancement_semantics", {})
    if "never an independent release verdict" not in str(fresh_sem.get("status_derivation")):
        bad.append("freshness/advancement is not derived from release-order status")
    if "restarts at the index" not in str((fresh_sem.get("verdict_readings") or {}).get("stale")):
        bad.append("the stale freshness reading does not restart advancement at the index")
    exact_parallel = fresh_sem.get("exact_head_parallel_advancement") or {}
    if exact_parallel.get("requires_slot_transfer") is not False:
        bad.append("exact-head parallel advancement is allowed to require slot transfer")
    if exact_parallel.get("refreshes_source_or_index") is not False:
        bad.append("exact-head parallel advancement is allowed to refresh the source or index")
    if exact_parallel.get("writes_or_credits_slot_receipts") is not False:
        bad.append("exact-head parallel advancement is allowed to write or credit slot receipts")
    if exact_parallel.get("closes_release_order_or_any_wave") is not False:
        bad.append("exact-head parallel advancement is allowed to close release ordering or a wave")
    if model.get("semantic_inputs_sha256") != input_hashes():
        bad.append("a semantic input hash is not current")
    return bad


def render(model: dict) -> str:
    w17 = model["wave17_evidence"]
    lines = [
        "# Release CI open-layer dependency model (generated)",
        "",
        (f"Generated by `results/ci/release_ci_openlayer_model.py` ({model['decision']}). "
         "The JSON beside this page is the machine-readable artifact. It is operational "
         "ordering evidence, not validation, not a release closure and not a wave closure. "
         "It deliberately depends on no HEAD hash; `probe` prints the live state and writes nothing."),
        "",
        "## Pinned open-wave state",
        "",
        (f"- open wave in `closing_record.py`: `{model['one_slot_contract']['open_wave']}` "
         f"(`{model['one_slot_contract']['open_wave_branch']}`)"),
        f"- wave-17 admission verdict: `{w17['admission']['verdict']}`",
        f"- resume now: `{w17['admission']['resume_now']}`",
        f"- first unheld precondition: `{w17['admission']['first_unheld_precondition']}`",
        f"- fixed-point candidate: `{w17['candidate_commit']}`",
        f"- red open head in the pinned observation: `{w17['red_open_head']}`",
        "",
        ("The stored wave-17 red rows remain failure evidence. They validate no candidate, "
         "and wave-17 closure would not be wave-21 closure."),
        "",
        ("The slot-overwrite guard has exactly the two alternatives the runbook enforces: "
         "the bytes are already archived, or they already belong to the closing run being "
         "continued. Permission to overwrite is not receipt greenness, freshness or wave provenance."),
        "",
        "## Terminal green exact-head evidence, without receipt-layer transfer",
        "",
        (f"The committed binding `{TERMINAL_GREEN_BINDING}` records terminal green hosted run "
         f"`{model['terminal_green_exact_head_evidence']['run_id']}` of subject commit "
         f"`{model['terminal_green_exact_head_evidence']['subject_commit']}`. That is real exact-head "
         "validation evidence of the subject commit, tree and content hash. Its machine-checked effect "
         "on the active slot is `none`; its release-order closure effect is `none_by_itself`; its wave "
         "closure effect is `none`; and it refreshes neither the source nor the index. The five-axis "
         "slot-credit contract below is unchanged."),
        "",
        "## Terminal red exact-head evidence, preserved without receipt-layer transfer",
        "",
        (f"The committed binding `{TERMINAL_RED_BINDING}` records terminal red hosted run "
         f"`{model['terminal_red_exact_head_evidence']['run_id']}` of subject commit "
         f"`{model['terminal_red_exact_head_evidence']['subject_commit']}`. It is real exact-head "
         "failure evidence of the subject commit, tree and content hash. Its full-tier receipt is "
         "stored byte-for-byte, while its missing extended-tier project validation receipt remains "
         "absent evidence rather than a pass. Its machine-checked effect on the active slot is `none`; "
         "its release-order closure effect is `none_by_itself`; its wave closure effect is `none`; and "
         "it refreshes neither the source nor the index. Even a later green exact-head row would not "
         "transfer receipt slots or close a wave by itself."),
        "",
        "## Exact open-layer receipt semantics",
        "",
        ("A receipt earns CI-layer credit only when all five axes in the JSON hold together: "
         "it is about the current contents, green/clean/complete for its own recorded run, "
         "open-wave provenance, not a run before the last archive, and not byte-identical to "
         "stored evidence. Those are separate axes. A green old receipt is still stale; an "
         "overwrite-permitted archived receipt is still not current; and an exact-head row "
         "writes or satisfies no slot receipt."),
        "",
        ("Freshness and advancement are also separate. `STALE` means source paths moved since "
         "the indexed source commit, so advancement restarts at the index; an unheld CI layer "
         "visible in that state is diagnostic evidence about artifacts of old contents, not the "
         "next closure step. `OPEN` means the source is fresh and the first unheld layer is the "
         "next layer to advance. Exact-head evidence may advance in parallel in either non-closed "
         "state, but only as evidence scoped to its exact commit and tree: it refreshes no source "
         "or index, writes or credits no receipt slot, and closes neither release ordering nor a wave."),
        "",
        ("Exact-head evidence is scoped to the exact commit and tree named by the row. "
         "Integration-head evidence is not the wave-17 tail-step evidence owed by D285; "
         "wave-17 tail evidence is not validation of a later integration head. A local row "
         "is machine-local/self-reported evidence, while a hosted row names a run that can "
         "be read again. Neither kind is a wave record, a slot receipt or release closure."),
        "",
        ("A verified bundle under `results/ci/final_head_local/` is different again: it is "
         "content-addressed transport evidence that makes rows reviewable in another clone. "
         "Because it is committed only by a descendant of its subject commit, it is never a "
         "clone-local gate-input row of the descendant HEAD. Its verdict remains scoped to "
         "the subject commit and tree inside the bundle; a consistent red bundle is preserved "
         "failure evidence, not validation, not slot credit and not closure."),
        "",
        ("The live probe may report preservation and admission, but it cannot authorize a "
         "slot transfer: the third precondition is execution as the owning fixed-point slot "
         "step, which a read-only probe cannot see or manufacture."),
        "",
        "## Release-order layers",
        "",
        "| layer | written by | may name |",
        "|---|---|---|",
    ]
    for row in model["release_order"]["layers"]:
        lines.append(f"| `{row['name']}` | `{row['written_by']}` | {row['may_name']} |")
    lines += [
        "",
        ("Preflight and cross-gzip may be swapped in the D107 runbook. The fixed-point "
         "execution order is nevertheless serialized exactly as the `fixedpoint_execution_order` "
         "array in the JSON, and the integration should not infer permission to parallelize "
         "other steps from that one documented swap."),
        "",
        "## Lawful moves while the CI layer is open",
        "",
        "| move | status | claim permitted | claim forbidden |",
        "|---|---|---|---|",
    ]
    for move in model["lawful_integration_moves"]:
        lines.append(f"| `{move['id']}` | `{move['status']}` | {move['claim_permitted']} | "
                     f"{move['claim_forbidden']} |")
    lines += [
        "",
        ("Exact-head evidence may advance without transferring the slot. It does not write "
         "the active receipts, does not close the D107 CI layer and does not close a wave. "
         "Its credit remains scoped to the exact commit and tree it names. Leaving the layer "
         "open is a lawful terminal state for an integration when the owning preconditions "
         "are absent."),
        "",
        "## Non-substitution rules",
        "",
    ]
    lines += [f"- `{r['id']}`: {r['rule']}." for r in model["non_substitution_rules"]]
    lines += [
        "",
        "## Boundary",
        "",
        ("Historical receipt bytes are never overwritten as the only copy and never copied "
         "forward as current evidence. A release-order CLOSED verdict, if later lawfully "
         "reached, is still not a wave-21 wave-closure claim. This artifact neither pushes "
         "nor instructs this worker to push the wave-17 branch; the pinned D285 observation "
         "is a starting-state observation, not a live branch monitor."),
        "",
    ]
    return "\n".join(lines)


def outputs() -> tuple[dict, dict[Path, str]]:
    model = build_model()
    return model, {MODEL_PATH: dumps(model), README_PATH: render(model)}


# ---------------------------------------------------------------- live probe


def object_hash(data: bytes) -> str:
    p = subprocess.run(["git", "hash-object", "--no-filters", "--stdin"], cwd=ROOT,
                       input=data, capture_output=True, check=False)
    return p.stdout.decode().strip() if p.returncode == 0 else ""


def slot_open_layer_semantics(row: dict) -> dict:
    """Per-axis receipt credit for one probe row, separate from overwrite permission."""
    if row["path"] not in RECEIPT_FILES:
        return {"applies_to_receipt_credit": False,
                "role": "companion slot artifact; not independently one of the three validation receipts",
                "overwrite_guard_still_applies": True,
                "exact_head_row_may_substitute": False}
    status = row.get("receipt_status") or {}
    codes = set(status.get("codes") or [])
    axes = {
        "content_fresh_for_current_contents": bool(row.get("names_current_content")),
        "green_clean_complete_for_its_recorded_run": bool(status) and not bool(status.get("red_or_incomplete")),
        "open_wave_provenance": status.get("provenance_status") == "open_wave_candidate",
        "run_not_before_last_archive": bool(status) and not bool(status.get("run_before_last_archive")),
        "not_byte_identical_to_stored_evidence": bool(status) and "byte_identical_to_stored_receipt" not in codes,
    }
    return {
        "applies_to_receipt_credit": True,
        "axes": axes,
        "slot_layer_credit": all(axes.values()),
        "uncredited_axes": sorted(k for k, v in axes.items() if not v),
        "overwrite_guard_is_separate": True,
        "exact_head_row_may_substitute": False,
        "reading": ("all receipt-credit axes hold" if all(axes.values()) else
                    "no CI-layer credit; the row may remain historical, stale, red or prior-run evidence"),
    }


def exact_row_scope(row: dict, index: int, head: str, tree: str) -> dict:
    """The evidentiary scope of one exact-head row, without crediting it beyond that scope."""
    source = row.get("source")
    exact = row.get("commit") == head and row.get("tree") == tree
    return {
        "row_index": index,
        "source": source,
        "full": bool(row.get("full")),
        "verdict": row.get("verdict"),
        "finished_utc": row.get("finished_utc"),
        "subject_commit": row.get("commit"),
        "subject_tree": row.get("tree"),
        "exactly_current_head_and_tree": exact,
        "run_id": row.get("run_id"),
        "portability": ("hosted row naming a run that can be read again" if source == "hosted" else
                         "machine-local self-reported row"),
        "evidence_scope": "the exact commit and tree named by the row, for the recorded test-tier evidence only",
        "active_slot_write_effect": "none",
        "release_order_closure_credit": "none_by_itself",
        "wave17_tail_credit": "not_established_by_row_alone",
        "wave17_tail_credit_requires": ["wave17 closing commit and tree", "owning admitted wave17 fixed-point tail context"],
    }


def ancestry_relation(commit: str, head: str) -> str:
    """The git relation of a bundle's subject commit to HEAD, named narrowly."""
    if commit == head:
        return "head"
    if subprocess.run(["git", "merge-base", "--is-ancestor", commit, head], cwd=ROOT,
                      check=False, capture_output=True).returncode == 0:
        return "ancestor_of_head"
    if subprocess.run(["git", "merge-base", "--is-ancestor", head, commit], cwd=ROOT,
                      check=False, capture_output=True).returncode == 0:
        return "descendant_of_head"
    return "not_in_head_history"


def tracked_export_fact(rel: str, head: str, tree: str) -> dict:
    """A compact probe fact for one tracked exact-head export, with no gate or slot credit."""
    data = (ROOT / rel).read_bytes()
    res = fx.verify(data, ROOT)
    fact = {"path": rel, "sha256": sha256(data), "verification_state": res["state"],
            "verification_verdict": res["verdict"], "problems": list(res["problems"])}
    try:
        bundle = json.loads(data)
        rows = fx.parse_rows(bundle["rows_file"]["text"])
    except (ValueError, KeyError, TypeError, AttributeError):
        rows = []
        bundle = {}
    full = [r for r in rows if isinstance(r, dict) and r.get("full")]
    latest = full[-1] if full else None
    commit = bundle.get("commit") if isinstance(bundle, dict) else None
    subject_tree = bundle.get("tree") if isinstance(bundle, dict) else None
    fact.update({
        "subject_commit": commit,
        "subject_tree": subject_tree,
        "rows": len(rows),
        "full_rows": len(full),
        "sources": sorted({str(r.get("source")) for r in rows if isinstance(r, dict)}),
        "red_rows": sum(isinstance(r, dict) and r.get("verdict") != "green" for r in rows),
        "latest_full_row": None if latest is None else {
            "source": latest.get("source"), "verdict": latest.get("verdict"),
            "finished_utc": latest.get("finished_utc"), "run_id": latest.get("run_id"),
        },
        "relation_to_head": ancestry_relation(commit, head) if isinstance(commit, str) else "unknown",
        "exactly_current_head_and_tree": bool(commit == head and subject_tree == tree),
        "gate_input_effect": "none_not_a_clone_local_gate_row",
        "active_slot_write_effect": "none",
        "release_order_closure_credit": "none_by_itself",
        "wave17_tail_credit": "not_established_by_tracked_export_alone",
        "evidence_scope": "the subject commit and tree inside the bundle only",
    })
    return fact


def tracked_exact_head_exports(head: str, tree: str) -> dict:
    """All committed exact-head export bundles visible in this tree, classified by scope."""
    facts = [tracked_export_fact(rel, head, tree) for rel in fx.stored_files(ROOT)]
    return {
        "store": f"{ci.CI_DIR}/{fx.STORE}",
        "verification_authority": "uv run python results/ci/final_head_export.py check",
        "facts": facts,
        "bundles": len(facts),
        "consistent_bundles": sum(f["verification_state"] == "consistent" for f in facts),
        "red_consistent_bundles": sum(f["verification_state"] == "consistent" and
                                      f["verification_verdict"] == "red" for f in facts),
        "exactly_current_head_bundles": sum(bool(f["exactly_current_head_and_tree"]) for f in facts),
        "ancestor_subject_bundles": sum(f["relation_to_head"] == "ancestor_of_head" for f in facts),
        "gate_effect": "none: the final-head gate reads only clone-local rows in the git directory",
        "slot_transfer_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave17_tail_effect": "not_established_by_tracked_export_alone",
        "boundary": ("a tracked export makes exact-head rows reviewable across clones; it does not make "
                     "them rows of this HEAD, does not validate a descendant, and does not transfer to a slot"),
    }


def terminal_green_probe(head: str, head_tree: str, content_hash: str) -> dict:
    """Live relation of the committed terminal-green binding to HEAD, with no scope transfer."""
    binding = read_json(TERMINAL_GREEN_BINDING)
    run = binding.get("run") or {}
    subject = run.get("commit")
    subject_tree = git("rev-parse", f"{subject}^{{tree}}", check=False) if isinstance(subject, str) else ""
    return {
        "artifact": TERMINAL_GREEN_BINDING,
        "artifact_sha256": sha256(read_bytes(TERMINAL_GREEN_BINDING)),
        "run_id": run.get("id"),
        "subject_commit": subject,
        "subject_tree": subject_tree,
        "subject_branch_at_observation": run.get("branch"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "content_tree_sha256_at_subject_commit": binding.get("content_tree_sha256_at_subject_commit"),
        "relation_to_head": ancestry_relation(subject, head) if isinstance(subject, str) else "unknown",
        "exactly_current_head_and_tree": bool(subject == head and subject_tree == head_tree),
        "content_hash_matches_current_head_content_hash": bool(
            binding.get("content_tree_sha256_at_subject_commit") == content_hash),
        "evidence_scope": "the exact subject commit, tree and content hash named by the binding only",
        "active_slot_write_effect": "none",
        "active_slot_credit_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave_closure_effect": "none",
        "wave17_tail_effect": "not_wave17_tail_evidence",
        "source_or_index_refresh_effect": "none",
        "diagnosis": ("terminal green exact-head evidence is present as scoped evidence; it does not repair, "
                      "write, credit or close the open CI receipt layer"),
    }


def terminal_red_probe(head: str, head_tree: str, content_hash: str) -> dict:
    """Live relation of the committed terminal-red binding to HEAD, with failure evidence preserved."""
    binding = read_json(TERMINAL_RED_BINDING)
    run = binding.get("run") or {}
    subject = run.get("commit")
    subject_tree = git("rev-parse", f"{subject}^{{tree}}", check=False) if isinstance(subject, str) else ""
    completeness = binding.get("receipt_tier_completeness") or {}
    return {
        "artifact": TERMINAL_RED_BINDING,
        "artifact_sha256": sha256(read_bytes(TERMINAL_RED_BINDING)),
        "run_id": run.get("id"),
        "subject_commit": subject,
        "subject_tree": subject_tree,
        "subject_branch_at_observation": run.get("branch"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "failing_test_count": len(binding.get("failing_tests") or []),
        "full_receipt_stored": completeness.get("full_receipt_stored"),
        "extended_receipt_stored": completeness.get("extended_receipt_stored"),
        "content_tree_sha256_at_subject_commit": binding.get("content_tree_sha256_at_subject_commit"),
        "relation_to_head": ancestry_relation(subject, head) if isinstance(subject, str) else "unknown",
        "exactly_current_head_and_tree": bool(subject == head and subject_tree == head_tree),
        "content_hash_matches_current_head_content_hash": bool(
            binding.get("content_tree_sha256_at_subject_commit") == content_hash),
        "evidence_scope": "the exact subject commit, tree and content hash named by the binding only",
        "active_slot_write_effect": "none",
        "active_slot_credit_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave_closure_effect": "none",
        "wave17_tail_effect": "not_wave17_tail_evidence",
        "source_or_index_refresh_effect": "none",
        "green_exact_head_validation_would_not_transfer_slots_or_close_a_wave": True,
        "diagnosis": ("terminal red exact-head evidence is present as scoped failure evidence; it does not repair, "
                      "write, credit or close the open CI receipt layer, and green exact-head evidence would not "
                      "transfer slots or close a wave by itself either"),
    }


def exact_head_evidence_probe(head: str, tree: str) -> dict:
    """Live rows of final_head_tests.py for HEAD, classified without transferring their scope."""
    logical_file = f"<git dir>/{fht.LOCAL_DIR}/{head}.jsonl"
    try:
        rows = fht.rows_of(head, ROOT)
    except (ValueError, TypeError):
        return {"state": "malformed_row_file_refused", "logical_file": logical_file,
                "rows": [], "full_rows": [], "latest_full_row": None,
                "tracked_export_bundles": tracked_exact_head_exports(head, tree),
                "collection_effect": "run the exact-head command again after preserving the malformed file aside; no earlier row speaks over the malformed ending"}
    if not all(isinstance(row, dict) for row in rows):
        return {"state": "malformed_row_file_refused", "logical_file": logical_file,
                "rows": [], "full_rows": [], "latest_full_row": None,
                "tracked_export_bundles": tracked_exact_head_exports(head, tree),
                "collection_effect": "run the exact-head command again after preserving the malformed file aside; no earlier row speaks over the malformed ending"}
    scoped = [exact_row_scope(row, i, head, tree) for i, row in enumerate(rows)]
    full = [row for row in scoped if row["full"]]
    latest = full[-1] if full else None
    state = "absent" if not rows else "no_full_row" if not full else "present"
    return {
        "state": state,
        "tree_comparison_basis": ("the full git tree object id recorded by final_head_tests.py rows; "
                                  "distinct from content_tree_sha256, which excludes results/ci/"),
        "logical_file": logical_file,
        "rows": scoped,
        "full_rows": full,
        "latest_full_row": latest,
        "green_exact_head_evidence_present": bool(latest and latest.get("verdict") == "green"),
        "red_exact_head_evidence_remains_visible": any(row.get("verdict") != "green" for row in full),
        "tracked_export_bundles": tracked_exact_head_exports(head, tree),
        "slot_transfer_effect": "none",
        "release_order_closure_effect": "none_by_itself",
        "wave17_tail_effect": "not_established_by_row_alone",
        "collection_is_lawful_evidence_advancement": True,
        "boundary": "a green row is exact-head evidence only; it neither writes nor credits the active slot receipts",
    }


def slot_facts() -> list[dict]:
    blobs = ci.archive_blobs(ROOT)
    head_content = ci.content_tree_sha256("HEAD")
    rows = []
    for rel in SLOT_FILES:
        path = ROOT / rel
        row = {"path": rel, "present": path.is_file(), "archive_matches": []}
        if path.is_file():
            data = path.read_bytes()
            mine = object_hash(data)
            row["sha256"] = sha256(data)
            row["archive_matches"] = sorted(p for p, blob in blobs.items() if blob == mine)
            if rel in RECEIPT_FILES:
                try:
                    parsed = json.loads(data)
                except ValueError:
                    parsed = {}
                provenance = ci.moved_receipt_report(data, ROOT, blobs=blobs, open_wave=open_wave())
                problems = ci.receipt_problems(parsed, head_content) if parsed else ["not a JSON object"]
                row["names_current_content"] = parsed.get("content_tree_sha256") == head_content
                row["receipt_status"] = ci.receipt_status_payload(rel, parsed, problems, provenance)
        row["open_layer_semantics"] = slot_open_layer_semantics(row)
        rows.append(row)
    return rows


def names_current_content(row: dict) -> bool:
    """The overwrite-guard sense of closure_runbook.slot_problems for one receipt row."""
    return bool(row.get("present") and not row.get("archive_matches") and row.get("names_current_content"))


def slot_overwrite_guard_state(slots: list[dict]) -> dict:
    """Evaluate the two alternatives of closure_runbook.slot_problems from probe-shaped rows.

    A file is safe to replace when it is absent, byte-preserved in the archive, a receipt
    naming the current content hash, or a non-receipt slot file while at least one current
    receipt anchors the continuing run. This is the exact overwrite guard; it is separate
    from whether any receipt is green or valid.
    """
    current_receipts = [row for row in slots if row["path"] in RECEIPT_FILES and names_current_content(row)]
    any_current = bool(current_receipts)
    rows = []
    for row in slots:
        receipt = row["path"] in RECEIPT_FILES
        archived = bool(row.get("archive_matches"))
        current = names_current_content(row)
        ok = (not row.get("present")) or archived or (receipt and current) or ((not receipt) and any_current)
        rows.append({"path": row["path"], "present": row.get("present"), "archived": archived,
                     "current_run_bytes": current, "nonreceipt_anchored_by_current_receipt": (not receipt) and any_current,
                     "overwrite_permitted_by_guard": ok})
    return {"holds": all(r["overwrite_permitted_by_guard"] for r in rows),
            "any_current_receipt": any_current,
            "rows": rows,
            "semantics": ("overwrite permission only; greenness, freshness and wave provenance are "
                          "separate receipt questions")}


def evaluate_actions(status: dict, slots: list[dict], w17: dict,
                     fixedpoint_context: dict | None = None) -> dict:
    """Evaluate actions visible to an integrator.

    `fixedpoint_context` is deliberately empty in `probe`: a JSON reading of files cannot
    prove that it is itself the owning fixed-point slot step. Tests may pass that context
    explicitly to exercise the conditional shape, but the live probe never manufactures it.
    """
    ci_layer = next((r for r in status.get("layers", []) if r.get("layer") == "ci"), {})
    freshness = release_freshness_advancement(status)
    all_preserved = all((not row.get("present")) or bool(row.get("archive_matches")) for row in slots)
    guard = slot_overwrite_guard_state(slots)
    admission = w17["admission"]
    source_moved = bool(status.get("source_paths_changed_since"))
    layer_open = not ci_layer.get("holds", False)
    context = fixedpoint_context or {}
    owning_slot_step_visible = bool(context.get("owning_slot_step_active"))
    transfer_preconditions_visible = bool(guard["holds"] and admission.get("resume_now"))
    transfer_lawful = bool(transfer_preconditions_visible and owning_slot_step_visible)
    exact_advancement_lawful = bool(
        freshness["exact_head_parallel_advancement"]["lawful_as_scoped_evidence_when_release_order_not_closed"])
    missing_transfer = []
    if not guard["holds"]:
        missing_transfer.append("slot_overwrite_guard")
    if not admission.get("resume_now"):
        missing_transfer.append("wave17_fixedpoint_admission")
    if not owning_slot_step_visible:
        missing_transfer.append("owning fixed-point slot step")
    actions = [
        {"action": "leave_ci_layer_open_and_report_it", "lawful": layer_open,
         "advances_release_order_freshness": False,
         "diagnostic_only_when_source_stale": bool(source_moved),
         "why": ("truthful reporting when the owning preconditions are absent; while the source is stale "
                 "this does not make CI repair the next closure step")},
        {"action": "integrate_source_and_restart_release_order", "lawful": source_moved,
         "advances_release_order_freshness": source_moved,
         "restart_layer": "index",
         "why": "source paths differ from the indexed source commit" if source_moved else
                "no source movement is currently visible"},
        {"action": "collect_exact_head_validation_without_slot_transfer", "lawful": exact_advancement_lawful,
         "slot_transfer_required": False,
         "advances_exact_head_evidence": True,
         "advances_release_order_freshness": False,
         "advances_slot_receipt_credit": False,
         "evidence_scope": "the exact commit and tree named by the row",
         "why": "evidence can advance while the one slot remains owned by the open wave"},
        {"action": "resume_wave17_fixedpoint_closure", "lawful": bool(admission.get("resume_now")),
         "why": ("the pinned admission artifact permits resume" if admission.get("resume_now") else
                 f"blocked by {admission.get('first_unheld_precondition')}")},
        {"action": "transfer_active_slot", "lawful": transfer_lawful,
         "preservation_and_admission_visible": transfer_preconditions_visible,
         "owning_fixed_point_slot_step_visible": owning_slot_step_visible,
         "missing_preconditions": missing_transfer,
         "why": ("all three preconditions are visible, including the owning fixed-point slot step"
                 if transfer_lawful else
                 "preservation/admission alone do not authorize mutation; the owning fixed-point slot step is required")},
        {"action": "transfer_slot_for_a_later_wave", "lawful": False,
         "why": "wave 17 is still the open wave and is not archived"},
        {"action": "claim_wave21_wave_closure", "lawful": False,
         "why": "no wave21 registry entry, slot ownership, receipts, record, outcome or fixed-point check exists"},
    ]
    receipt_credit_rows = [
        {"path": row["path"],
         "slot_layer_credit": (row.get("open_layer_semantics") or {}).get("slot_layer_credit"),
         "uncredited_axes": (row.get("open_layer_semantics") or {}).get("uncredited_axes")}
        for row in slots if row["path"] in RECEIPT_FILES
    ]
    return {
        "release_order_verdict": status.get("verdict"),
        "release_order_next_step": status.get("next_step"),
        "freshness_advancement": freshness,
        "ci_layer_holds": bool(ci_layer.get("holds")),
        "ci_layer_problems": list(ci_layer.get("problems", [])),
        "receipt_slot_credit_rows": receipt_credit_rows,
        "historical_slot_bytes_preserved_elsewhere": all_preserved,
        "slot_overwrite_guard": guard,
        "active_slot_contains_an_only_copy": any(row.get("present") and not row["overwrite_permitted_by_guard"]
                                                for row in guard["rows"]),
        "wave17_admission": dict(admission),
        "actions": actions,
        "forbidden_regardless": [
            "copying archived receipt bytes forward as current evidence",
            "editing a receipt content hash or status field",
            "overwriting active bytes that are neither archived nor part of the current closing run",
            "treating red wave-17 evidence as validation",
            "treating wave17 closure as wave21 closure",
            "treating exact-head evidence as release closure",
            "treating integration exact-head evidence as wave17 tail evidence",
            "treating wave17 exact-head evidence as validation of a later integration head",
            "treating overwrite permission as receipt greenness, freshness or wave provenance",
        ],
    }


def probe() -> dict:
    status = ro.status(ROOT)
    slots = slot_facts()
    w17 = read_json(W17_ADMISSION)
    head = git("rev-parse", "HEAD")
    tree = ci.content_tree_sha256("HEAD")
    head_tree = git("rev-parse", "HEAD^{tree}")
    return {
        "schema": PROBE_SCHEMA,
        "decision": DECISION,
        "model": relpath(MODEL_PATH),
        "model_sha256": sha256(MODEL_PATH.read_bytes()) if MODEL_PATH.is_file() else None,
        "depends_on_head": True,
        "head": head,
        "branch": git("branch", "--show-current"),
        "content_tree_sha256": tree,
        "head_tree": head_tree,
        "release_ordering": status,
        "freshness_advancement": release_freshness_advancement(status),
        "open_wave": open_wave(),
        "slot_files": slots,
        "exact_head_evidence": exact_head_evidence_probe(head, head_tree),
        "terminal_green_exact_head_evidence": terminal_green_probe(head, head_tree, tree),
        "terminal_red_exact_head_evidence": terminal_red_probe(head, head_tree, tree),
        "evaluation": evaluate_actions(status, slots, w17),
        "non_claims": [
            "this probe is a live operational reading, not validation",
            "it closes no release head and no wave",
            "its remote-independent wave17 admission data are pinned evidence, not a live remote monitor",
            "terminal green exact-head evidence is scoped evidence only and neither transfers slots nor closes a wave",
            "terminal red exact-head evidence is scoped failure evidence only and neither transfers slots nor closes a wave",
        ],
    }


# ---------------------------------------------------------------- commands


def cmd_write(_args) -> int:
    model, out = outputs()
    bad = model_problems(model)
    if bad:
        print("release CI open-layer model: invalid\n  - " + "\n  - ".join(bad))
        return 2
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in out.items():
        path.write_text(text)
        print(f"wrote {relpath(path)}")
    return 0


def check() -> list[str]:
    model, out = outputs()
    bad = model_problems(model)
    for path, text in out.items():
        if not path.is_file():
            bad.append(f"{relpath(path)} is absent")
        elif path.read_text() != text:
            bad.append(f"{relpath(path)} is not the current rendering")
    return bad


def cmd_check(_args) -> int:
    bad = check()
    if bad:
        print("release CI open-layer model: not current\n  - " + "\n  - ".join(bad))
        return 1
    print("release CI open-layer model: ok")
    return 0


def cmd_probe(_args) -> int:
    print(dumps(probe()), end="")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("write", help="write the committed model and rendering")
    sub.add_parser("check", help="fail unless the committed files are current and valid")
    sub.add_parser("probe", help="print the live integration state as JSON; write nothing")
    args = ap.parse_args(argv)
    return {"write": cmd_write, "check": cmd_check, "probe": cmd_probe}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
