#!/usr/bin/env python3
"""Exact-final-head alignment evidence for the GitHub/HF release artifacts (D308).

POST HOC evidence engineering. This script reads immutable git objects only.  It
compares the source commit named by the committed release indexes at one exact
final head with that head, classifies every changed path under the D107 release
order, and separates three claims that are easy to collapse:

* the release input is source-aligned under D107;
* the published bytes are byte-exact artifacts of the final head; and
* the release may be uploaded.

Only the first is supported for the wave-22 final head measured here.  Nothing
is rebuilt, uploaded, tagged, published or decided.  The script contacts no
network and reads no credential.

    uv run python scripts/release_exact_finalhead_alignment.py build
    uv run python scripts/release_exact_finalhead_alignment.py check

``build`` is deterministic for a fixed git object store and fixed builder
scripts.  ``check`` is a read-only fixed-point check of the committed JSON and
Markdown rendering.  The artifact is historical evidence about the wave-22
final head, not validation of that head and not a release-order verdict.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_release as br
import release_ordering as ro

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/release_exact_finalhead_alignment.py"
SCHEMA = "malha-release-exact-finalhead-alignment/2"
DECISION = "D308"
DECISION_W24 = "D322"
LANE = "release-hf-exactfinalhead-artifact-alignment"
LANE_W24 = "release-hf-source-ff474-exactfinalhead-alignment"
REPORT_REL = "results/release/exact_finalhead_alignment.json"
DOC_REL = "docs/EXACT_FINALHEAD_ALIGNMENT.md"
REPORT = ROOT / REPORT_REL
DOC = ROOT / DOC_REL

# The exact final head whose independent wave-22 verifier report found the
# ancestor-source boundary.  The source commit is not typed here: it is read
# from the two release indexes stored in this immutable commit.
W22_FINAL_HEAD = "76a3876505b24e3b76c41c9696735d62ab21eb9f"
# The wave-23 integrated final head named by the independent verifier.  The
# source commit is still read from immutable release-index objects, never
# assumed.  D322 deepens the cascade evidence for that already-integrated head;
# it does not validate the head and does not move the release input.
W23_FINAL_HEAD = "811a912bd6594648034bf5be738e4c2973ff6bb4"
W23_EXPECTED_SOURCE = "ff47424db0b703f8fad47f864426ba9cdaf36010"
# The wave-25 integrated final head whose exact hosted validation is now
# terminally green in both tiers (D338).  The release/HF artifacts still name
# the same ancestor source; the green binding is read from the committed
# intake evidence, never transcribed.
W25_FINAL_HEAD = "888beb69f653aeb1b3b4a30112df14af17df563c"
W25_EXPECTED_SOURCE = "ff47424db0b703f8fad47f864426ba9cdaf36010"
DECISION_W25 = "D338"
LANE_W25 = "hf-exactfinalhead-releasealignment-endgame"
GREEN_BINDING_REL = "results/repro/hosted_validation_w25_exactfinalhead_green/EXACTFINALHEAD_GREEN_VALIDATION_BINDING.json"
GREEN_BINDING = ROOT / GREEN_BINDING_REL
GREEN_RUN_ID = 48049938119
SEMANTIC_INPUTS = (
    SCRIPT,
    "scripts/release_ordering.py",
    "scripts/build_release.py",
)
SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dumps(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def git(*args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=ROOT, check=False, capture_output=True, text=True
    )
    if check and proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout


def git_bytes(*args: str) -> bytes:
    proc = subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True)
    return proc.stdout


def has_commit(commit: str) -> bool:
    proc = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}^{{commit}}"],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    return proc.returncode == 0


def is_ancestor(ancestor: str, descendant: str) -> bool:
    proc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    if proc.returncode not in (0, 1):
        raise SystemExit(f"git merge-base could not compare {ancestor} and {descendant}")
    return proc.returncode == 0


def show_json(ref: str, path: str) -> dict[str, Any]:
    return json.loads(git_bytes("show", f"{ref}:{path}"))


def commit_time(ref: str) -> int:
    return int(git("show", "-s", "--format=%ct", ref).strip())


def input_hashes() -> dict[str, str]:
    return {rel: sha256((ROOT / rel).read_bytes()) for rel in SEMANTIC_INPUTS}


def slim_rule(path: str) -> str | None:
    for name, pattern, _why in br.SLIM_EXCLUDE:
        if pattern.search(path):
            return name
    return None


def diff_rows(source: str, head: str) -> list[dict[str, Any]]:
    raw = git("diff", "--name-status", f"{source}..{head}")
    rows: list[dict[str, Any]] = []
    for line in raw.splitlines():
        if not line:
            continue
        parts = line.split("\t")
        rows.append(classify_changed_path(parts[0], parts[-1]))
    return rows


def tree_digest_without_release(ref: str) -> str:
    """Digest the object identities that build_release packages, before slim filters."""
    return ro.tree_digest(ref, lambda p: p.startswith(br.EXCLUDE_PREFIX))


def classify_changes(rows: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        key = row["release_order_class"]
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


def classify_changed_path(status: str, path: str) -> dict[str, Any]:
    """Classify one git name-status row with the same rules as diff_rows."""
    layer = ro.layer_of(path) or "source"
    packaged = not path.startswith(br.EXCLUDE_PREFIX)
    rule = slim_rule(path) if packaged else "release_index"
    return {
        "path": path,
        "git_status": status,
        "release_order_class": layer,
        "packaged_by_build_release": packaged,
        "bundle_if_packaged": br.bundle_of(path) if packaged else None,
        "slim_rule": rule,
        "slim_snapshot_input_before_dangling_link_adjustment": packaged and rule is None,
        "is_source_movement_under_d107": layer == "source",
    }


def cascade_commit_rows(source: str, head: str) -> list[dict[str, Any]]:
    """Enumerate the immutable commit cascade from source to head.

    This is deliberately neutral evidence: it exposes the exact layer sequence,
    including any index-layer revisit, rather than calling the sequence a proof
    that the D107 close held or that validation passed.
    """
    commits = git("rev-list", "--reverse", f"{source}..{head}").splitlines()
    rows: list[dict[str, Any]] = []
    previous = source
    for position, commit in enumerate(commits, 1):
        meta = git("show", "-s", "--format=%P%x00%s", commit).rstrip("\n")
        parent_text, subject = meta.split("\x00", 1)
        parents = parent_text.split() if parent_text else []
        raw = git("diff-tree", "--no-commit-id", "--name-status", "-r", commit)
        changed: list[dict[str, Any]] = []
        for line in raw.splitlines():
            if not line:
                continue
            parts = line.split("\t")
            changed.append(classify_changed_path(parts[0], parts[-1]))
        rows.append(
            {
                "position": position,
                "commit": commit,
                "subject": subject,
                "parents": parents,
                "parent_is_previous_cascade_commit": parents == [previous],
                "changed_path_count": len(changed),
                "changed_path_count_by_release_order_class": classify_changes(changed),
                "touches_source_path_under_d107": any(
                    row["is_source_movement_under_d107"] for row in changed
                ),
                "changed_paths": changed,
            }
        )
        previous = commit
    return rows


def immutable_hf_builder_cascade_state(head: str) -> dict[str, Any]:
    """Read the HF builder fixed-point receipt stored in one immutable commit."""
    receipt = show_json(head, "results/release/hf_builder_cascade.json")
    nodes = []
    for row in (receipt.get("final_scan") or {}).get("nodes") or []:
        nodes.append(
            {
                "name": row.get("name"),
                "index_source_commit": row.get("index_source_commit"),
                "measured_source_commit": row.get("measured_source_commit"),
                "stale_builders": row.get("stale_builders"),
                "native_bad": row.get("native_bad"),
            }
        )
    return {
        "path": "results/release/hf_builder_cascade.json",
        "schema": receipt.get("schema"),
        "decision": receipt.get("decision"),
        "fixed_point": receipt.get("fixed_point"),
        "manual_hash_edits": receipt.get("manual_hash_edits"),
        "uploaded": receipt.get("uploaded"),
        "action_count": len(receipt.get("actions") or []),
        "nodes": nodes,
    }


def immutable_publication_package_state(head: str) -> dict[str, Any]:
    """Read only the owner/publication boundary fields pinned at the exact head."""
    package = show_json(head, "results/release/publication_evidence_package.json")
    provenance = package.get("source_provenance") or {}
    publication = package.get("publication_state") or {}
    return {
        "path": "results/release/publication_evidence_package.json",
        "schema": package.get("schema"),
        "decision": package.get("decision"),
        "source_provenance": {
            key: provenance.get(key)
            for key in (
                "release_source_commit",
                "release_source_tree",
                "generation_head_descends_from_source_commit",
                "hf_manifest_names_same_commit",
                "hf_plan_names_same_commit",
                "source_commit_is_the_release_input_not_necessarily_the_package_commit",
                "finding_10_clarification",
            )
        },
        "publication_state": {
            key: publication.get(key)
            for key in (
                "owner_decision_made",
                "github_release_created",
                "huggingface_uploaded",
                "upload_performed",
                "credential_value_read",
                "credential_embedded",
                "package_is_authorization",
            )
        },
    }


def wave24_cascade_evidence(w23_measurement: dict[str, Any]) -> dict[str, Any]:
    """D322 follow-up evidence for the wave-23 ff474 ancestor-source boundary."""
    head = w23_measurement["exact_final_head"]["commit"]
    source = w23_measurement["artifact_source_reading"]["source_commit"]
    rows = cascade_commit_rows(source, head)
    hf_state = immutable_hf_builder_cascade_state(head)
    publication = immutable_publication_package_state(head)
    index_positions = [
        row["position"]
        for row in rows
        if row["changed_path_count_by_release_order_class"].get("index")
    ]
    proof_positions = [
        row["position"]
        for row in rows
        if row["changed_path_count_by_release_order_class"].get("cross_gzip")
        or row["changed_path_count_by_release_order_class"].get("offline_proof")
    ]
    index_revisit = bool(
        index_positions and proof_positions and max(index_positions) > min(proof_positions)
    )
    hf_nodes_measure_source = bool(hf_state["nodes"]) and all(
        node["index_source_commit"] == source
        and node["measured_source_commit"] == source
        and node["stale_builders"] == []
        and node["native_bad"] == []
        for node in hf_state["nodes"]
    )
    prov = publication["source_provenance"]
    pub = publication["publication_state"]
    return {
        "decision": DECISION_W24,
        "lane": LANE_W24,
        "exact_final_head": w23_measurement["exact_final_head"],
        "artifact_source_reading": w23_measurement["artifact_source_reading"],
        "relation": w23_measurement["relation"],
        "changed_paths": w23_measurement["changed_paths"],
        "claim_boundary": w23_measurement["claim_boundary"],
        "evidence_meaning": w23_measurement["evidence_meaning"],
        "commit_cascade": {
            "commits_are_read_from_immutable_git_objects": True,
            "forms_single_parent_chain_from_source_to_exact_final_head": bool(rows)
            and rows[-1]["commit"] == head
            and all(row["parent_is_previous_cascade_commit"] for row in rows),
            "index_layer_commit_positions": index_positions,
            "proof_layer_commit_positions": proof_positions,
            "index_layer_revisitation_after_first_proof_commit": index_revisit,
            "rows": rows,
        },
        "hf_builder_cascade_at_exact_final_head": hf_state,
        "publication_package_at_exact_final_head": publication,
        "cross_artifact_agreement": {
            "indexes_and_hf_builder_nodes_name_the_same_ancestor_source": hf_nodes_measure_source,
            "publication_package_names_the_same_ancestor_source": prov.get("release_source_commit") == source,
            "publication_package_disclaims_exact_final_head_upload_plan": (
                "does not redescribe" in str(prov.get("finding_10_clarification"))
                and "exact-final-head upload plan" in str(prov.get("finding_10_clarification"))
            ),
            "hf_builder_cascade_fixed_point": hf_state["fixed_point"] is True,
            "no_owner_action_or_publication_state_is_true": all(
                pub.get(key) is False
                for key in (
                    "owner_decision_made",
                    "github_release_created",
                    "huggingface_uploaded",
                    "upload_performed",
                    "credential_value_read",
                    "credential_embedded",
                    "package_is_authorization",
                )
            ),
        },
        "reading": {
            "supports": [
                "the wave-23 release/HF indexes stored at the exact final head intentionally name the ancestor source commit ff47424db0b7",
                "the exact final head descends from that source and no D107 source path moved between them",
                "the immutable cascade commits, HF builder fixed-point receipt and publication-package boundary agree on that ancestor-source reading",
            ],
            "does_not_support": [
                "exact-final-head publication evidence",
                "byte equality of a hypothetical final-head rebuild",
                "release-order closure or validation of the wave-23 final head",
                "owner authorization, credential scope, tag choice, upload success or publication",
            ],
            "index_revisit_meaning": (
                "the cascade exposes an index-layer remote-state refresh after the first proof-layer commit; "
                "that ordering is evidence about what was regenerated, not a release-order verdict"
            ),
        },
        "owner_and_upload_boundary": {
            "owner_decision_made": False,
            "owner_action_authorized": False,
            "github_release_created": False,
            "github_tag_chosen": False,
            "huggingface_uploaded": False,
            "huggingface_tag_created": False,
            "arxiv_submission_prepared_or_made": False,
            "pull_request_opened": False,
        },
    }


def green_binding_state(head: str) -> dict[str, Any]:
    """Read the committed green hosted-validation intake binding (D338).

    The binding is post-head evidence committed by the owning intake script; it
    is read from the working tree, not from the immutable head object, because
    it did not exist at that head.  Every number inside it is generated from
    the byte-stored receipts by the intake machinery.
    """
    binding = json.loads(GREEN_BINDING.read_bytes())
    tiers = []
    for row in binding.get("tiers") or []:
        tests = row.get("tests") or {}
        tiers.append(
            {
                "tier": row.get("tier"),
                "receipt_stored": row.get("receipt_stored"),
                "green": row.get("green"),
                "tests_green": row.get("tests_green"),
                "tests_passed": tests.get("passed"),
                "tests_skipped": tests.get("skipped"),
                "receipt_sha256": row.get("sha256"),
                "artifact_zip_digest": row.get("artifact_zip_digest"),
            }
        )
    counts = binding.get("counts_as") or {}
    return {
        "path": GREEN_BINDING_REL,
        "sha256": sha256(GREEN_BINDING.read_bytes()),
        "schema": binding.get("schema"),
        "decision": binding.get("decision"),
        "verdict": binding.get("verdict"),
        "tests_verdict": binding.get("tests_verdict"),
        "run": binding.get("run"),
        "content_tree_sha256_at_exact_final_head": binding.get(
            "content_tree_sha256_at_exact_final_head"
        ),
        "failing_test_count": len(binding.get("failing_tests") or []),
        "steps_not_passed": binding.get("steps_not_passed"),
        "jobs_not_succeeded": binding.get("jobs_not_succeeded"),
        "tiers": tiers,
        "counts_as": {
            key: counts.get(key)
            for key in (
                "completed_hosted_validation_run_evidence_at_exact_final_head",
                "green_validation_evidence",
                "red_validation_evidence",
                "container_reproduction_evidence",
                "exact_final_head_publication_evidence_for_release_artifacts",
                "evidence_for_any_other_commit",
                "independent_or_third_party_execution",
                "release_order_closure",
                "upload_tag_publication_or_owner_decision",
            )
        },
        "binding_is_post_head_intake_evidence_not_a_head_object": True,
    }


def wave25_cascade_evidence(w25_measurement: dict[str, Any]) -> dict[str, Any]:
    """D338 follow-up evidence for the wave-25 exact final head after green validation."""
    head = w25_measurement["exact_final_head"]["commit"]
    source = w25_measurement["artifact_source_reading"]["source_commit"]
    rows = cascade_commit_rows(source, head)
    hf_state = immutable_hf_builder_cascade_state(head)
    publication = immutable_publication_package_state(head)
    green = green_binding_state(head)
    index_positions = [
        row["position"]
        for row in rows
        if row["changed_path_count_by_release_order_class"].get("index")
    ]
    proof_positions = [
        row["position"]
        for row in rows
        if row["changed_path_count_by_release_order_class"].get("cross_gzip")
        or row["changed_path_count_by_release_order_class"].get("offline_proof")
    ]
    index_revisit = bool(
        index_positions and proof_positions and max(index_positions) > min(proof_positions)
    )
    hf_nodes_measure_source = bool(hf_state["nodes"]) and all(
        node["index_source_commit"] == source
        and node["measured_source_commit"] == source
        and node["stale_builders"] == []
        and node["native_bad"] == []
        for node in hf_state["nodes"]
    )
    prov = publication["source_provenance"]
    pub = publication["publication_state"]
    green_tiers_ok = bool(green["tiers"]) and all(
        tier["receipt_stored"] is True and tier["green"] is True and tier["tests_green"] is True
        for tier in green["tiers"]
    )
    return {
        "decision": DECISION_W25,
        "lane": LANE_W25,
        "exact_final_head": w25_measurement["exact_final_head"],
        "artifact_source_reading": w25_measurement["artifact_source_reading"],
        "relation": w25_measurement["relation"],
        "changed_paths": w25_measurement["changed_paths"],
        "claim_boundary": w25_measurement["claim_boundary"],
        "evidence_meaning": w25_measurement["evidence_meaning"],
        "commit_cascade": {
            "commits_are_read_from_immutable_git_objects": True,
            "forms_single_parent_chain_from_source_to_exact_final_head": bool(rows)
            and rows[-1]["commit"] == head
            and all(row["parent_is_previous_cascade_commit"] for row in rows),
            "index_layer_commit_positions": index_positions,
            "proof_layer_commit_positions": proof_positions,
            "index_layer_revisitation_after_first_proof_commit": index_revisit,
            "rows": rows,
        },
        "hf_builder_cascade_at_exact_final_head": hf_state,
        "publication_package_at_exact_final_head": publication,
        "green_validation_binding": green,
        "cross_artifact_agreement": {
            "indexes_and_hf_builder_nodes_name_the_same_ancestor_source": hf_nodes_measure_source,
            "publication_package_names_the_same_ancestor_source": prov.get("release_source_commit") == source,
            "publication_package_disclaims_exact_final_head_upload_plan": (
                "does not redescribe" in str(prov.get("finding_10_clarification"))
                and "exact-final-head upload plan" in str(prov.get("finding_10_clarification"))
            ),
            "hf_builder_cascade_fixed_point": hf_state["fixed_point"] is True,
            "no_owner_action_or_publication_state_is_true": all(
                pub.get(key) is False
                for key in (
                    "owner_decision_made",
                    "github_release_created",
                    "huggingface_uploaded",
                    "upload_performed",
                    "credential_value_read",
                    "credential_embedded",
                    "package_is_authorization",
                )
            ),
            "green_binding_is_for_the_exact_final_head": (
                (green["run"] or {}).get("commit") == head
            ),
            "green_binding_run_is_the_terminal_hosted_run": (
                (green["run"] or {}).get("id") == GREEN_RUN_ID
                and (green["run"] or {}).get("conclusion") == "success"
            ),
            "green_binding_verdict_is_green_in_both_tiers": (
                green["verdict"] == "green"
                and green["tests_verdict"] == "green"
                and green_tiers_ok
                and green["failing_test_count"] == 0
                and green["steps_not_passed"] == []
                and green["jobs_not_succeeded"] == []
            ),
            "green_binding_content_tree_matches_the_exact_final_head": (
                green["content_tree_sha256_at_exact_final_head"] == ro.content_digest(head)
            ),
            "green_evidence_is_not_publication_container_closure_or_owner_evidence": all(
                green["counts_as"].get(key) is False
                for key in (
                    "container_reproduction_evidence",
                    "exact_final_head_publication_evidence_for_release_artifacts",
                    "evidence_for_any_other_commit",
                    "independent_or_third_party_execution",
                    "release_order_closure",
                    "upload_tag_publication_or_owner_decision",
                )
            )
            and green["counts_as"].get("green_validation_evidence") is True
            and green["counts_as"].get("red_validation_evidence") is False,
        },
        "reading": {
            "supports": [
                "the wave-25 exact final head is terminally green in both hosted validation tiers at exactly this commit, byte-bound to the stored receipts",
                "the release/HF indexes stored at that head still intentionally name the ancestor source commit ff47424db0b7",
                "the exact final head descends from that source; the D107 source-alignment state is measured, not assumed",
            ],
            "does_not_support": [
                "exact-final-head publication evidence",
                "byte equality of a hypothetical final-head rebuild",
                "release-order closure or validation transfer of preserved receipt slots",
                "container reproduction, third-party or independent-operator execution evidence",
                "owner authorization, credential scope, tag choice, upload success or publication",
                "green validation evidence for any commit other than the exact final head",
            ],
            "index_revisit_meaning": (
                "the cascade exposes the exact layer sequence of the integration merges; "
                "merge commits mean the cascade is not a single-parent chain, and that ordering "
                "is evidence about what was regenerated, not a release-order verdict"
            ),
            "green_validation_meaning": (
                "the terminal green hosted validation of the exact final head refreshes the "
                "provenance state after which the release/HF artifacts are aligned; it does not "
                "rebuild, republish or redescribe those artifacts, which remain ancestor-source "
                "artifacts and not exact-final-head publication evidence"
            ),
        },
        "owner_and_upload_boundary": {
            "owner_decision_made": False,
            "owner_action_authorized": False,
            "github_release_created": False,
            "github_tag_chosen": False,
            "huggingface_uploaded": False,
            "huggingface_tag_created": False,
            "arxiv_submission_prepared_or_made": False,
            "pull_request_opened": False,
        },
    }


def claim_rows(rel: dict[str, Any]) -> dict[str, dict[str, Any]]:
    source_aligned = rel["d107_source_digest"]["equal"] is True
    packaged_equal = rel["packaged_tree_digest"]["equal"] is True
    no_source_movement = rel["all_changes_are_release_layers_or_downstream_evidence"] is True
    ancestor = rel["source_is_ancestor_of_exact_final_head"] is True
    supported = source_aligned and no_source_movement and ancestor
    return {
        "release_input_is_d107_source_aligned_with_the_exact_final_head": {
            "status": "supported" if source_aligned and no_source_movement and ancestor else "contradicted",
            "meaning": (
                "the commits differ only in D107 layer paths or exactly named "
                "release-derived downstream evidence"
            ),
        },
        "release_artifacts_are_exact_final_head_publication_evidence": {
            "status": "contradicted",
            "meaning": (
                "the committed indexes name an ancestor source commit, and this alignment "
                "artifact is not a rebuild, upload receipt or release-order closure"
            ),
        },
        "packaged_input_tree_is_byte_identical_at_source_and_final_head": {
            "status": "contradicted" if not packaged_equal else "supported",
            "meaning": (
                "build_release packages tracked non-release/ files, including regenerated "
                "proof and downstream-evidence files"
            ),
        },
        "a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes": {
            "status": "contradicted",
            "meaning": (
                "the committed indexes name the ancestor while a rebuild would name the final "
                "head, deterministic archive member time is the source commit time"
                + (
                    ", and in this measurement the packaged tree also differs"
                    if not packaged_equal
                    else "; in this measurement the packaged input tree is identical, which still does not make the committed index an exact-head build"
                )
            ),
        },
        "alignment_evidence_closes_the_release_order": {
            "status": "contradicted",
            "meaning": "make release-order and make release-closure-check remain the only authorities",
        },
        "alignment_evidence_validates_the_exact_final_head": {
            "status": "not_measured_here",
            "meaning": "this artifact reads git topology and object identities, not a validation receipt",
        },
        "owner_action_or_upload_is_authorized": {
            "status": "contradicted",
            "meaning": "owner choice, scoped credentials and the release-order gates remain outside this artifact",
        },
        "ancestor_source_label_is_a_defect_by_itself": {
            "status": "contradicted" if supported else "not_measured_here",
            "meaning": (
                "under D107 an ancestor source label is the fixed-point design when only "
                "layer/downstream evidence moved; the byte-exactness boundary remains separate"
            ),
        },
    }


def build(head: str = W22_FINAL_HEAD, *, include_wave24_cascade: bool = True,
          include_wave25_cascade: bool = True) -> dict[str, Any]:
    if not HEX40.fullmatch(head):
        raise SystemExit("--head must be a full lowercase commit id")
    if not has_commit(head):
        raise SystemExit(f"exact final head {head} is not in this clone")

    gh_index = show_json(head, "release/v22-exploratory/RELEASE.json")
    hf_index = show_json(head, "release/hf-v2.2/MANIFEST.json")
    gh_source = gh_index["source"]
    hf_source = hf_index["source"]
    if gh_source["commit"] != hf_source["commit"]:
        raise SystemExit("the GitHub and HF indexes at the exact final head name different commits")
    source = gh_source["commit"]
    if not has_commit(source):
        raise SystemExit(f"release source commit {source} is not in this clone")

    rows = diff_rows(source, head)
    source_digests = {
        "definition": "scripts/release_ordering.py source_digest: git object identities outside every D107 layer and downstream evidence",
        "at_artifact_source": ro.source_digest(source),
        "at_exact_final_head": ro.source_digest(head),
    }
    source_digests["equal"] = source_digests["at_artifact_source"] == source_digests[
        "at_exact_final_head"
    ]
    packaged_digests = {
        "definition": "git object identities under every tracked path except release/, before slim-snapshot exclusions",
        "at_artifact_source": tree_digest_without_release(source),
        "at_exact_final_head": tree_digest_without_release(head),
    }
    packaged_digests["equal"] = packaged_digests["at_artifact_source"] == packaged_digests[
        "at_exact_final_head"
    ]
    commits = git("rev-list", "--reverse", f"{source}..{head}").splitlines()
    source_movements = sorted(row["path"] for row in rows if row["is_source_movement_under_d107"])
    packaged_rows = [row for row in rows if row["packaged_by_build_release"]]
    relation = {
        "source_is_ancestor_of_exact_final_head": is_ancestor(source, head),
        "same_commit": source == head,
        "same_tree": gh_source["tree"] == git("rev-parse", f"{head}^{{tree}}").strip(),
        "commit_count_from_source_to_exact_final_head": len(commits),
        "commits_from_source_to_exact_final_head": commits,
        "commit_time_epoch": {
            "artifact_source": commit_time(source),
            "exact_final_head": commit_time(head),
            "equal": commit_time(source) == commit_time(head),
        },
        "d107_source_digest": source_digests,
        "packaged_tree_digest": packaged_digests,
        "changed_path_count": len(rows),
        "changed_packaged_path_count": len(packaged_rows),
        "changed_release_index_path_count": len(rows) - len(packaged_rows),
        "changed_path_count_by_release_order_class": classify_changes(rows),
        "unclassified_source_movements": source_movements,
        "all_changes_are_release_layers_or_downstream_evidence": not source_movements,
    }
    state = (
        "d107_source_aligned_but_not_exact_final_head_bytes"
        if (
            relation["source_is_ancestor_of_exact_final_head"]
            and source_digests["equal"]
            and relation["all_changes_are_release_layers_or_downstream_evidence"]
        )
        else "not_aligned_as_measured_here"
    )
    relation["alignment_state"] = state
    aligned = state == "d107_source_aligned_but_not_exact_final_head_bytes"
    if aligned:
        supports = [
            "the exact final head descends from the source commit named by both release indexes",
            "under the D107 release-order source definition, no source path moved between those commits",
            "every changed path is a release-order layer path or exactly named downstream evidence",
        ]
        if packaged_digests["equal"]:
            supports.append(
                "the packaged input trees are identical, although the committed artifact identity metadata still names the ancestor commit"
            )
        else:
            supports.append(
                "the packaged input tree nevertheless differs, because downstream/proof files are inside the release payload"
            )
    else:
        supports = [
            "the measured git relation and changed-path classification are reported negatively; alignment is not inferred"
        ]

    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "lane": LANE,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "post_hoc": True,
        "semantic_inputs_sha256": input_hashes(),
        "network_and_credential_boundary": {
            "network_contacted": False,
            "credential_read": False,
            "credential_embedded": False,
            "remote_written": False,
            "artifact_rebuilt": False,
        },
        "exact_final_head": {
            "commit": head,
            "tree": git("rev-parse", f"{head}^{{tree}}").strip(),
            "scope": "the immutable exact final head supplied to this build; the committed artifact uses the wave-22 integrated final head",
            "validation_is_not_measured_or_implied": True,
        },
        "artifact_source_reading": {
            "source_commit": source,
            "source_tree": gh_source["tree"],
            "source_commit_time_epoch": gh_source["commit_time"],
            "github_index_at_exact_final_head": "release/v22-exploratory/RELEASE.json",
            "hf_index_at_exact_final_head": "release/hf-v2.2/MANIFEST.json",
            "github_and_hf_indexes_name_same_source": gh_source["commit"] == hf_source["commit"],
            "github_and_hf_indexes_name_same_tree": gh_source["tree"] == hf_source["tree"],
            "indexes_are_read_from_the_exact_final_head_git_object": True,
            "not_the_working_tree_index_after_later_commits": True,
        },
        "relation": relation,
        "changed_paths": rows,
        "evidence_meaning": {
            "supports": supports,
            "does_not_support": [
                "exact-final-head publication evidence",
                "byte equality of a hypothetical final-head rebuild",
                "release-order closure",
                "validation of the final head",
                "owner authorization, credential scope, tag choice or upload success",
            ],
            "alignment_state": state,
            "exact_final_head_publication_evidence": False,
            "hypothetical_exact_head_rebuild_byte_equality": False,
            "why_byte_exactness_is_separate": (
                "D107 source equality deliberately excludes layer and downstream-evidence paths "
                "so the release fixed point can exist. build_release still packages tracked "
                "non-release/ files, so changes in those generated evidence files are real "
                "payload differences even when they are not source movement under D107."
            ),
        },
        "claim_boundary": claim_rows(relation),
        "operator_alignment_procedure": {
            "procedure_is_design_not_execution_or_authorization": True,
            "not_executed_here": True,
            "steps": [
                "choose the intended exact final head outside this artifact",
                "run make release-order and make release-closure-check at that head; this artifact does not replace either command",
                "run this script against that full commit id and inspect both the D107 source digest and packaged-tree digest",
                "if byte-exact final-head publication artifacts are required, rebuild the release and HF artifacts from that head with the owning builders, then redo every dependent proof, CI and closure layer",
                "only after owner authorization and scoped credentials outside the repository may any upload command be considered",
            ],
        },
        "negative_controls": [
            "a source-path change between the two commits must make the alignment state not_aligned_as_measured_here",
            "calling the artifact exact-final-head publication evidence must fail validation",
            "an owner-action or upload flag set true must fail validation",
            "equality of the packaged-tree digests must not be asserted while the generated changed packaged paths are non-empty",
        ],
        "owner_and_upload_boundary": {
            "owner_decision_made": False,
            "owner_action_authorized": False,
            "github_release_created": False,
            "github_tag_chosen": False,
            "huggingface_uploaded": False,
            "huggingface_tag_created": False,
            "arxiv_submission_prepared_or_made": False,
            "pull_request_opened": False,
        },
    }
    if include_wave24_cascade:
        # D322 is additive evidence about the already-integrated wave-23 head.
        # The recursive measurement is only a measurement input here; the
        # follow-up section extracts it and adds the per-commit/cross-artifact
        # cascade evidence.  It is not validation of either head.
        w23_measurement = build(W23_FINAL_HEAD, include_wave24_cascade=False, include_wave25_cascade=False)
        w23_measurement["exact_final_head"] = {
            **w23_measurement["exact_final_head"],
            "scope": "the immutable wave-23 integrated final head measured by the D322 cascade section; not validation of that head",
        }
        report["wave24_exact_finalhead_cascade"] = wave24_cascade_evidence(w23_measurement)
    if include_wave25_cascade:
        # D338 is additive evidence about the already-integrated wave-25 head
        # after its terminal green hosted validation.  The measurement is only
        # a measurement input; it is not validation of either head and it moves
        # no release input, receipt slot or publication state.
        w25_measurement = build(W25_FINAL_HEAD, include_wave24_cascade=False, include_wave25_cascade=False)
        w25_measurement["exact_final_head"] = {
            **w25_measurement["exact_final_head"],
            "scope": "the immutable wave-25 integrated final head measured by the D338 cascade section after green validation; not validation of that head beyond the byte-stored binding",
        }
        report["wave25_exact_finalhead_green_cascade"] = wave25_cascade_evidence(w25_measurement)
    errors = validate_report(report, require_wave24_cascade=include_wave24_cascade,
                             require_wave25_cascade=include_wave25_cascade)
    if errors:
        raise SystemExit("generated invalid alignment report:\n" + "\n".join(errors))
    return report


def scan_secrets(obj: Any) -> list[str]:
    text = obj if isinstance(obj, str) else json.dumps(obj, sort_keys=True, ensure_ascii=False)
    return sorted(set(SECRET_SHAPE.findall(text)))


def validate_wave24_cascade(cascade: dict[str, Any]) -> list[str]:
    """Static internal-consistency validation of the D322 cascade section."""
    errors: list[str] = []
    if cascade.get("decision") != DECISION_W24:
        errors.append("wave-24 cascade decision is not D322")
    if cascade.get("lane") != LANE_W24:
        errors.append("wave-24 cascade lane is not the ff474 exact-final-head lane")
    head = (cascade.get("exact_final_head") or {}).get("commit", "")
    source = (cascade.get("artifact_source_reading") or {}).get("source_commit", "")
    if not HEX40.fullmatch(head):
        errors.append("wave-23 cascade exact final head is not a full commit id")
    if not HEX40.fullmatch(source):
        errors.append("wave-23 cascade source is not a full commit id")
    if head and head != W23_FINAL_HEAD:
        errors.append("wave-23 cascade exact final head is not the pinned integrated head")
    if source and source != W23_EXPECTED_SOURCE:
        errors.append("wave-23 cascade source is not the pinned ff474 ancestor source")

    rel = cascade.get("relation") or {}
    changed_paths = cascade.get("changed_paths") or []
    ancestor = rel.get("source_is_ancestor_of_exact_final_head")
    if not isinstance(ancestor, bool):
        errors.append("wave-23 cascade artifact-source ancestry is not a boolean")
    if rel.get("same_commit") is not (head == source):
        errors.append("wave-23 cascade same_commit does not follow from the two commit ids")
    dig = rel.get("d107_source_digest") or {}
    digests_valid = all(
        HEX64.fullmatch(str(dig.get(key, "")))
        for key in ("at_artifact_source", "at_exact_final_head")
    )
    if not digests_valid:
        errors.append("wave-23 cascade D107 source digests are not sha256 values")
    source_digests_equal = bool(
        digests_valid and dig.get("at_artifact_source") == dig.get("at_exact_final_head")
    )
    if dig.get("equal") is not source_digests_equal:
        errors.append("wave-23 cascade D107 digest equality does not follow from its digests")
    pack = rel.get("packaged_tree_digest") or {}
    pack_valid = all(
        HEX64.fullmatch(str(pack.get(key, "")))
        for key in ("at_artifact_source", "at_exact_final_head")
    )
    if not pack_valid:
        errors.append("wave-23 cascade packaged-tree digests are not sha256 values")
    pack_digests_equal = bool(
        pack_valid and pack.get("at_artifact_source") == pack.get("at_exact_final_head")
    )
    if pack.get("equal") is not pack_digests_equal:
        errors.append("wave-23 cascade packaged-tree equality does not follow from its digests")
    packaged = [row for row in changed_paths if row.get("packaged_by_build_release") is True]
    if rel.get("changed_path_count") != len(changed_paths):
        errors.append("wave-23 cascade changed-path count does not match the rows")
    if rel.get("changed_packaged_path_count") != len(packaged):
        errors.append("wave-23 cascade changed packaged-path count does not match the rows")
    if pack_digests_equal and packaged:
        errors.append("wave-23 cascade packaged equality is asserted despite changed packaged paths")
    source_rows = [row for row in changed_paths if row.get("release_order_class") == "source"]
    if sorted(row.get("path") for row in source_rows) != sorted(
        rel.get("unclassified_source_movements") or []
    ):
        errors.append("wave-23 cascade source movements do not match the source-class rows")
    if rel.get("changed_path_count_by_release_order_class") != classify_changes(changed_paths):
        errors.append("wave-23 cascade changed-path class counts do not follow from the rows")
    all_layer_or_downstream = not source_rows
    if rel.get("all_changes_are_release_layers_or_downstream_evidence") is not all_layer_or_downstream:
        errors.append("wave-23 cascade layer/downstream summary does not follow from the rows")
    aligned = bool(ancestor and source_digests_equal and all_layer_or_downstream)
    expected_state = (
        "d107_source_aligned_but_not_exact_final_head_bytes"
        if aligned
        else "not_aligned_as_measured_here"
    )
    if rel.get("alignment_state") != expected_state:
        errors.append("wave-23 cascade alignment state is not the computed state")

    rows = (cascade.get("commit_cascade") or {}).get("rows") or []
    commit_list = rel.get("commits_from_source_to_exact_final_head") or []
    if rel.get("commit_count_from_source_to_exact_final_head") != len(commit_list):
        errors.append("wave-23 cascade commit count does not match its commit list")
    if len(rows) != len(commit_list):
        errors.append("wave-23 cascade row count does not match its commit list")
    if [row.get("commit") for row in rows] != commit_list:
        errors.append("wave-23 cascade rows are not in the exact source-to-head commit order")
    expected_chain = bool(rows) and rows[-1].get("commit") == head and all(
        row.get("parent_is_previous_cascade_commit") is True for row in rows
    )
    chain = cascade.get("commit_cascade") or {}
    if chain.get("forms_single_parent_chain_from_source_to_exact_final_head") is not expected_chain:
        errors.append("wave-23 cascade single-parent-chain summary does not follow from the rows")
    for position, row in enumerate(rows, 1):
        if row.get("position") != position:
            errors.append("wave-23 cascade row positions are not consecutive")
        changed = row.get("changed_paths") or []
        if row.get("changed_path_count") != len(changed):
            errors.append("wave-23 cascade per-commit changed-path count does not match rows")
        if row.get("changed_path_count_by_release_order_class") != classify_changes(changed):
            errors.append("wave-23 cascade per-commit class counts do not match rows")
        if row.get("touches_source_path_under_d107") is not any(
            item.get("release_order_class") == "source" for item in changed
        ):
            errors.append("wave-23 cascade source-touch flag does not match rows")
    index_positions = [
        row.get("position")
        for row in rows
        if (row.get("changed_path_count_by_release_order_class") or {}).get("index")
    ]
    proof_positions = [
        row.get("position")
        for row in rows
        if (row.get("changed_path_count_by_release_order_class") or {}).get("cross_gzip")
        or (row.get("changed_path_count_by_release_order_class") or {}).get("offline_proof")
    ]
    if chain.get("index_layer_commit_positions") != index_positions:
        errors.append("wave-23 cascade index positions do not follow from the rows")
    if chain.get("proof_layer_commit_positions") != proof_positions:
        errors.append("wave-23 cascade proof positions do not follow from the rows")
    expected_revisit = bool(
        index_positions and proof_positions and max(index_positions) > min(proof_positions)
    )
    if chain.get("index_layer_revisitation_after_first_proof_commit") is not expected_revisit:
        errors.append("wave-23 cascade index-revisit flag does not follow from the rows")

    hf = cascade.get("hf_builder_cascade_at_exact_final_head") or {}
    nodes = hf.get("nodes") or []
    expected_hf_agreement = bool(nodes) and all(
        node.get("index_source_commit") == source
        and node.get("measured_source_commit") == source
        and node.get("stale_builders") == []
        and node.get("native_bad") == []
        for node in nodes
    )
    publication = cascade.get("publication_package_at_exact_final_head") or {}
    prov = publication.get("source_provenance") or {}
    pub = publication.get("publication_state") or {}
    expected_publication_source = prov.get("release_source_commit") == source
    clarification = str(prov.get("finding_10_clarification"))
    expected_disclaimer = (
        "does not redescribe" in clarification and "exact-final-head upload plan" in clarification
    )
    owner_false_keys = (
        "owner_decision_made",
        "github_release_created",
        "huggingface_uploaded",
        "upload_performed",
        "credential_value_read",
        "credential_embedded",
        "package_is_authorization",
    )
    expected_no_owner = all(pub.get(key) is False for key in owner_false_keys)
    agreement = cascade.get("cross_artifact_agreement") or {}
    expected_agreement = {
        "indexes_and_hf_builder_nodes_name_the_same_ancestor_source": expected_hf_agreement,
        "publication_package_names_the_same_ancestor_source": expected_publication_source,
        "publication_package_disclaims_exact_final_head_upload_plan": expected_disclaimer,
        "hf_builder_cascade_fixed_point": hf.get("fixed_point") is True,
        "no_owner_action_or_publication_state_is_true": expected_no_owner,
    }
    for key, expected in expected_agreement.items():
        if agreement.get(key) is not expected:
            errors.append(f"wave-23 cascade agreement {key} does not follow from the pinned states")

    meaning = cascade.get("evidence_meaning") or {}
    if meaning.get("exact_final_head_publication_evidence") is not False:
        errors.append("wave-23 cascade claims exact-final-head publication evidence")
    if meaning.get("hypothetical_exact_head_rebuild_byte_equality") is not False:
        errors.append("wave-23 cascade claims exact-head rebuild byte equality")
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure",
        "validation of the final head",
        "owner authorization",
    ):
        if not any(phrase in row for row in (meaning.get("does_not_support") or [])):
            errors.append(f"wave-23 cascade evidence non-support boundary missing: {phrase}")
    claims = cascade.get("claim_boundary") or {}
    expected_claims = {
        "release_input_is_d107_source_aligned_with_the_exact_final_head": (
            "supported" if aligned else "contradicted"
        ),
        "release_artifacts_are_exact_final_head_publication_evidence": "contradicted",
        "packaged_input_tree_is_byte_identical_at_source_and_final_head": (
            "supported" if pack_digests_equal else "contradicted"
        ),
        "a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes": "contradicted",
        "alignment_evidence_closes_the_release_order": "contradicted",
        "alignment_evidence_validates_the_exact_final_head": "not_measured_here",
        "owner_action_or_upload_is_authorized": "contradicted",
        "ancestor_source_label_is_a_defect_by_itself": (
            "contradicted" if aligned else "not_measured_here"
        ),
    }
    for key, status in expected_claims.items():
        if (claims.get(key) or {}).get("status") != status:
            errors.append(f"wave-23 cascade claim boundary {key} is not {status}")
    for key in (
        "owner_decision_made",
        "owner_action_authorized",
        "github_release_created",
        "github_tag_chosen",
        "huggingface_uploaded",
        "huggingface_tag_created",
        "arxiv_submission_prepared_or_made",
        "pull_request_opened",
    ):
        if (cascade.get("owner_and_upload_boundary") or {}).get(key) is not False:
            errors.append(f"wave-23 cascade owner/upload boundary {key} is not false")
    reading = cascade.get("reading") or {}
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure or validation",
        "owner authorization",
    ):
        if not any(phrase in row for row in (reading.get("does_not_support") or [])):
            errors.append(f"wave-23 cascade non-support boundary missing: {phrase}")
    return errors


def validate_wave25_cascade(cascade: dict[str, Any]) -> list[str]:
    """Static internal-consistency validation of the D338 cascade section."""
    errors: list[str] = []
    if cascade.get("decision") != DECISION_W25:
        errors.append("wave-25 cascade decision is not D338")
    if cascade.get("lane") != LANE_W25:
        errors.append("wave-25 cascade lane is not the ff474 exact-final-head lane")
    head = (cascade.get("exact_final_head") or {}).get("commit", "")
    source = (cascade.get("artifact_source_reading") or {}).get("source_commit", "")
    if not HEX40.fullmatch(head):
        errors.append("wave-25 cascade exact final head is not a full commit id")
    if not HEX40.fullmatch(source):
        errors.append("wave-25 cascade source is not a full commit id")
    if head and head != W25_FINAL_HEAD:
        errors.append("wave-25 cascade exact final head is not the pinned integrated head")
    if source and source != W25_EXPECTED_SOURCE:
        errors.append("wave-25 cascade source is not the pinned ff474 ancestor source")

    rel = cascade.get("relation") or {}
    changed_paths = cascade.get("changed_paths") or []
    ancestor = rel.get("source_is_ancestor_of_exact_final_head")
    if not isinstance(ancestor, bool):
        errors.append("wave-25 cascade artifact-source ancestry is not a boolean")
    if rel.get("same_commit") is not (head == source):
        errors.append("wave-25 cascade same_commit does not follow from the two commit ids")
    dig = rel.get("d107_source_digest") or {}
    digests_valid = all(
        HEX64.fullmatch(str(dig.get(key, "")))
        for key in ("at_artifact_source", "at_exact_final_head")
    )
    if not digests_valid:
        errors.append("wave-25 cascade D107 source digests are not sha256 values")
    source_digests_equal = bool(
        digests_valid and dig.get("at_artifact_source") == dig.get("at_exact_final_head")
    )
    if dig.get("equal") is not source_digests_equal:
        errors.append("wave-25 cascade D107 digest equality does not follow from its digests")
    pack = rel.get("packaged_tree_digest") or {}
    pack_valid = all(
        HEX64.fullmatch(str(pack.get(key, "")))
        for key in ("at_artifact_source", "at_exact_final_head")
    )
    if not pack_valid:
        errors.append("wave-25 cascade packaged-tree digests are not sha256 values")
    pack_digests_equal = bool(
        pack_valid and pack.get("at_artifact_source") == pack.get("at_exact_final_head")
    )
    if pack.get("equal") is not pack_digests_equal:
        errors.append("wave-25 cascade packaged-tree equality does not follow from its digests")
    packaged = [row for row in changed_paths if row.get("packaged_by_build_release") is True]
    if rel.get("changed_path_count") != len(changed_paths):
        errors.append("wave-25 cascade changed-path count does not match the rows")
    if rel.get("changed_packaged_path_count") != len(packaged):
        errors.append("wave-25 cascade changed packaged-path count does not match the rows")
    if pack_digests_equal and packaged:
        errors.append("wave-25 cascade packaged equality is asserted despite changed packaged paths")
    source_rows = [row for row in changed_paths if row.get("release_order_class") == "source"]
    if sorted(row.get("path") for row in source_rows) != sorted(
        rel.get("unclassified_source_movements") or []
    ):
        errors.append("wave-25 cascade source movements do not match the source-class rows")
    if rel.get("changed_path_count_by_release_order_class") != classify_changes(changed_paths):
        errors.append("wave-25 cascade changed-path class counts do not follow from the rows")
    all_layer_or_downstream = not source_rows
    if rel.get("all_changes_are_release_layers_or_downstream_evidence") is not all_layer_or_downstream:
        errors.append("wave-25 cascade layer/downstream summary does not follow from the rows")
    aligned = bool(ancestor and source_digests_equal and all_layer_or_downstream)
    expected_state = (
        "d107_source_aligned_but_not_exact_final_head_bytes"
        if aligned
        else "not_aligned_as_measured_here"
    )
    if rel.get("alignment_state") != expected_state:
        errors.append("wave-25 cascade alignment state is not the computed state")

    rows = (cascade.get("commit_cascade") or {}).get("rows") or []
    commit_list = rel.get("commits_from_source_to_exact_final_head") or []
    if rel.get("commit_count_from_source_to_exact_final_head") != len(commit_list):
        errors.append("wave-25 cascade commit count does not match its commit list")
    if len(rows) != len(commit_list):
        errors.append("wave-25 cascade row count does not match its commit list")
    if [row.get("commit") for row in rows] != commit_list:
        errors.append("wave-25 cascade rows are not in the exact source-to-head commit order")
    expected_chain = bool(rows) and rows[-1].get("commit") == head and all(
        row.get("parent_is_previous_cascade_commit") is True for row in rows
    )
    chain = cascade.get("commit_cascade") or {}
    if chain.get("forms_single_parent_chain_from_source_to_exact_final_head") is not expected_chain:
        errors.append("wave-25 cascade single-parent-chain summary does not follow from the rows")
    for position, row in enumerate(rows, 1):
        if row.get("position") != position:
            errors.append("wave-25 cascade row positions are not consecutive")
        changed = row.get("changed_paths") or []
        if row.get("changed_path_count") != len(changed):
            errors.append("wave-25 cascade per-commit changed-path count does not match rows")
        if row.get("changed_path_count_by_release_order_class") != classify_changes(changed):
            errors.append("wave-25 cascade per-commit class counts do not match rows")
        if row.get("touches_source_path_under_d107") is not any(
            item.get("release_order_class") == "source" for item in changed
        ):
            errors.append("wave-25 cascade source-touch flag does not match rows")
    index_positions = [
        row.get("position")
        for row in rows
        if (row.get("changed_path_count_by_release_order_class") or {}).get("index")
    ]
    proof_positions = [
        row.get("position")
        for row in rows
        if (row.get("changed_path_count_by_release_order_class") or {}).get("cross_gzip")
        or (row.get("changed_path_count_by_release_order_class") or {}).get("offline_proof")
    ]
    if chain.get("index_layer_commit_positions") != index_positions:
        errors.append("wave-25 cascade index positions do not follow from the rows")
    if chain.get("proof_layer_commit_positions") != proof_positions:
        errors.append("wave-25 cascade proof positions do not follow from the rows")
    expected_revisit = bool(
        index_positions and proof_positions and max(index_positions) > min(proof_positions)
    )
    if chain.get("index_layer_revisitation_after_first_proof_commit") is not expected_revisit:
        errors.append("wave-25 cascade index-revisit flag does not follow from the rows")

    hf = cascade.get("hf_builder_cascade_at_exact_final_head") or {}
    nodes = hf.get("nodes") or []
    expected_hf_agreement = bool(nodes) and all(
        node.get("index_source_commit") == source
        and node.get("measured_source_commit") == source
        and node.get("stale_builders") == []
        and node.get("native_bad") == []
        for node in nodes
    )
    publication = cascade.get("publication_package_at_exact_final_head") or {}
    prov = publication.get("source_provenance") or {}
    pub = publication.get("publication_state") or {}
    expected_publication_source = prov.get("release_source_commit") == source
    clarification = str(prov.get("finding_10_clarification"))
    expected_disclaimer = (
        "does not redescribe" in clarification and "exact-final-head upload plan" in clarification
    )
    owner_false_keys = (
        "owner_decision_made",
        "github_release_created",
        "huggingface_uploaded",
        "upload_performed",
        "credential_value_read",
        "credential_embedded",
        "package_is_authorization",
    )
    expected_no_owner = all(pub.get(key) is False for key in owner_false_keys)
    agreement = cascade.get("cross_artifact_agreement") or {}
    expected_agreement = {
        "indexes_and_hf_builder_nodes_name_the_same_ancestor_source": expected_hf_agreement,
        "publication_package_names_the_same_ancestor_source": expected_publication_source,
        "publication_package_disclaims_exact_final_head_upload_plan": expected_disclaimer,
        "hf_builder_cascade_fixed_point": hf.get("fixed_point") is True,
        "no_owner_action_or_publication_state_is_true": expected_no_owner,
    }
    for key, expected in expected_agreement.items():
        if agreement.get(key) is not expected:
            errors.append(f"wave-25 cascade agreement {key} does not follow from the pinned states")

    meaning = cascade.get("evidence_meaning") or {}
    if meaning.get("exact_final_head_publication_evidence") is not False:
        errors.append("wave-25 cascade claims exact-final-head publication evidence")
    if meaning.get("hypothetical_exact_head_rebuild_byte_equality") is not False:
        errors.append("wave-25 cascade claims exact-head rebuild byte equality")
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure",
        "validation of the final head",
        "owner authorization",
    ):
        if not any(phrase in row for row in (meaning.get("does_not_support") or [])):
            errors.append(f"wave-25 cascade evidence non-support boundary missing: {phrase}")
    claims = cascade.get("claim_boundary") or {}
    expected_claims = {
        "release_input_is_d107_source_aligned_with_the_exact_final_head": (
            "supported" if aligned else "contradicted"
        ),
        "release_artifacts_are_exact_final_head_publication_evidence": "contradicted",
        "packaged_input_tree_is_byte_identical_at_source_and_final_head": (
            "supported" if pack_digests_equal else "contradicted"
        ),
        "a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes": "contradicted",
        "alignment_evidence_closes_the_release_order": "contradicted",
        "alignment_evidence_validates_the_exact_final_head": "not_measured_here",
        "owner_action_or_upload_is_authorized": "contradicted",
        "ancestor_source_label_is_a_defect_by_itself": (
            "contradicted" if aligned else "not_measured_here"
        ),
    }
    for key, status in expected_claims.items():
        if (claims.get(key) or {}).get("status") != status:
            errors.append(f"wave-25 cascade claim boundary {key} is not {status}")
    for key in (
        "owner_decision_made",
        "owner_action_authorized",
        "github_release_created",
        "github_tag_chosen",
        "huggingface_uploaded",
        "huggingface_tag_created",
        "arxiv_submission_prepared_or_made",
        "pull_request_opened",
    ):
        if (cascade.get("owner_and_upload_boundary") or {}).get(key) is not False:
            errors.append(f"wave-25 cascade owner/upload boundary {key} is not false")
    reading = cascade.get("reading") or {}
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure or validation",
        "owner authorization",
    ):
        if not any(phrase in row for row in (reading.get("does_not_support") or [])):
            errors.append(f"wave-25 cascade non-support boundary missing: {phrase}")
    green = cascade.get("green_validation_binding") or {}
    if green.get("schema") != "malha-hosted-validation-w25-exactfinalhead-green/1":
        errors.append("wave-25 green binding is not the exact-final-head green intake schema")
    if green.get("decision") != DECISION_W25:
        errors.append("wave-25 green binding decision is not D338")
    run = green.get("run") or {}
    if run.get("id") != GREEN_RUN_ID or run.get("commit") != head:
        errors.append("wave-25 green binding does not pin the terminal run of the exact final head")
    if run.get("conclusion") != "success":
        errors.append("wave-25 green binding run is not a success")
    if green.get("verdict") != "green" or green.get("tests_verdict") != "green":
        errors.append("wave-25 green binding verdict is not green")
    if green.get("failing_test_count") != 0 or green.get("steps_not_passed") != [] or green.get("jobs_not_succeeded") != []:
        errors.append("wave-25 green binding carries a failing test, unpassed step or unsucceeded job")
    tiers = green.get("tiers") or []
    if len(tiers) != 2 or not all(
        t.get("receipt_stored") is True and t.get("green") is True and t.get("tests_green") is True
        and isinstance(t.get("tests_passed"), int) and isinstance(t.get("tests_skipped"), int)
        and HEX64.fullmatch(str(t.get("receipt_sha256") or ""))
        for t in tiers
    ):
        errors.append("wave-25 green binding tiers are not both receipt-stored green with hashed receipts")
    counts = green.get("counts_as") or {}
    for key, want in (
        ("completed_hosted_validation_run_evidence_at_exact_final_head", True),
        ("green_validation_evidence", True),
        ("red_validation_evidence", False),
        ("container_reproduction_evidence", False),
        ("exact_final_head_publication_evidence_for_release_artifacts", False),
        ("evidence_for_any_other_commit", False),
        ("independent_or_third_party_execution", False),
        ("release_order_closure", False),
        ("upload_tag_publication_or_owner_decision", False),
    ):
        if counts.get(key) is not want:
            errors.append(f"wave-25 green binding counts_as {key} is not {want}")
    agreement25 = cascade.get("cross_artifact_agreement") or {}
    if agreement25.get("green_binding_content_tree_matches_the_exact_final_head") is not True:
        errors.append("wave-25 green binding content tree does not match the exact final head")
    for key in (
        "green_binding_is_for_the_exact_final_head",
        "green_binding_run_is_the_terminal_hosted_run",
        "green_binding_verdict_is_green_in_both_tiers",
        "green_evidence_is_not_publication_container_closure_or_owner_evidence",
    ):
        if agreement25.get(key) is not True:
            errors.append(f"wave-25 cascade agreement {key} is not true")
    reading25 = cascade.get("reading") or {}
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure",
        "owner authorization",
        "container reproduction",
    ):
        if not any(phrase in row for row in (reading25.get("does_not_support") or [])):
            errors.append(f"wave-25 cascade non-support boundary missing: {phrase}")
    return errors


def validate_report(report: dict[str, Any], *, require_wave24_cascade: bool = True,
                     require_wave25_cascade: bool = True) -> list[str]:
    """Static integrity validation. This function deliberately reads no git object."""
    errors: list[str] = []
    if report.get("schema") != SCHEMA:
        errors.append("schema is not the exact-final-head alignment schema")
    if report.get("decision") != DECISION:
        errors.append("decision is not D308")
    if report.get("generated_artifact") is not True or report.get("post_hoc") is not True:
        errors.append("generated/post-hoc markers were weakened")

    head = (report.get("exact_final_head") or {}).get("commit", "")
    source = (report.get("artifact_source_reading") or {}).get("source_commit", "")
    if not HEX40.fullmatch(head):
        errors.append("exact final head is not a full lowercase commit id")
    if not HEX40.fullmatch(source):
        errors.append("artifact source is not a full lowercase commit id")
    rel = report.get("relation") or {}
    ancestor = rel.get("source_is_ancestor_of_exact_final_head")
    if not isinstance(ancestor, bool):
        errors.append("artifact-source ancestry is not a boolean")
    if rel.get("same_commit") is not (head == source):
        errors.append("same_commit does not follow from the two commit ids")
    dig = (rel.get("d107_source_digest") or {})
    for key in ("at_artifact_source", "at_exact_final_head"):
        if not HEX64.fullmatch(str(dig.get(key, ""))):
            errors.append(f"D107 source digest {key} is not a sha256")
    digests_valid = all(
        HEX64.fullmatch(str(dig.get(key, ""))) for key in ("at_artifact_source", "at_exact_final_head")
    )
    source_digests_equal = bool(
        digests_valid and dig.get("at_artifact_source") == dig.get("at_exact_final_head")
    )
    if dig.get("equal") is not source_digests_equal:
        errors.append("D107 source digest equality flag does not follow from its digests")
    pack = (rel.get("packaged_tree_digest") or {})
    for key in ("at_artifact_source", "at_exact_final_head"):
        if not HEX64.fullmatch(str(pack.get(key, ""))):
            errors.append(f"packaged-tree digest {key} is not a sha256")
    pack_digests_equal = (
        HEX64.fullmatch(str(pack.get("at_artifact_source", ""))) is not None
        and pack.get("at_artifact_source") == pack.get("at_exact_final_head")
    )
    if pack.get("equal") is not pack_digests_equal:
        errors.append("packaged-tree digest equality flag does not follow from its digests")
    rows = report.get("changed_paths") or []
    if rel.get("changed_path_count") != len(rows):
        errors.append("changed path count does not match the rows")
    packaged = [row for row in rows if row.get("packaged_by_build_release") is True]
    if rel.get("changed_packaged_path_count") != len(packaged):
        errors.append("changed packaged path count does not match the rows")
    if pack_digests_equal and packaged:
        errors.append("packaged-tree digest equality is asserted despite changed packaged paths")
    source_rows = [row for row in rows if row.get("release_order_class") == "source"]
    if sorted(row.get("path") for row in source_rows) != sorted(
        rel.get("unclassified_source_movements") or []
    ):
        errors.append("unclassified source movements do not match the source-class rows")
    if rel.get("changed_path_count_by_release_order_class") != classify_changes(rows):
        errors.append("changed-path class counts do not follow from the rows")
    all_layer_or_downstream = not source_rows
    if rel.get("all_changes_are_release_layers_or_downstream_evidence") is not all_layer_or_downstream:
        errors.append("the layer/downstream-change summary does not follow from the rows")
    aligned = bool(ancestor and source_digests_equal and all_layer_or_downstream)
    expected_state = (
        "d107_source_aligned_but_not_exact_final_head_bytes" if aligned else "not_aligned_as_measured_here"
    )
    if rel.get("alignment_state") != expected_state:
        errors.append(f"alignment state is not the computed {expected_state}")
    if rel.get("commit_count_from_source_to_exact_final_head") != len(
        rel.get("commits_from_source_to_exact_final_head") or []
    ):
        errors.append("commit count does not match the commit list")

    meaning = report.get("evidence_meaning") or {}
    if meaning.get("exact_final_head_publication_evidence") is not False:
        errors.append("the artifact claims exact-final-head publication evidence")
    if meaning.get("hypothetical_exact_head_rebuild_byte_equality") is not False:
        errors.append("the artifact claims rebuild byte equality")
    for phrase in (
        "exact-final-head publication evidence",
        "release-order closure",
        "validation of the final head",
        "owner authorization",
    ):
        if not any(phrase in row for row in (meaning.get("does_not_support") or [])):
            errors.append(f"non-support boundary missing: {phrase}")

    claims = report.get("claim_boundary") or {}
    expected = {
        "release_input_is_d107_source_aligned_with_the_exact_final_head": (
            "supported" if aligned else "contradicted"
        ),
        "release_artifacts_are_exact_final_head_publication_evidence": "contradicted",
        "packaged_input_tree_is_byte_identical_at_source_and_final_head": (
            "supported" if pack_digests_equal else "contradicted"
        ),
        "a_hypothetical_exact_final_head_rebuild_would_have_the_same_bytes": "contradicted",
        "alignment_evidence_closes_the_release_order": "contradicted",
        "alignment_evidence_validates_the_exact_final_head": "not_measured_here",
        "owner_action_or_upload_is_authorized": "contradicted",
        "ancestor_source_label_is_a_defect_by_itself": (
            "contradicted" if aligned else "not_measured_here"
        ),
    }
    for key, status in expected.items():
        if (claims.get(key) or {}).get("status") != status:
            errors.append(f"claim boundary {key} is not {status}")

    boundary = report.get("owner_and_upload_boundary") or {}
    for key in (
        "owner_decision_made",
        "owner_action_authorized",
        "github_release_created",
        "github_tag_chosen",
        "huggingface_uploaded",
        "huggingface_tag_created",
        "arxiv_submission_prepared_or_made",
        "pull_request_opened",
    ):
        if boundary.get(key) is not False:
            errors.append(f"owner/upload boundary {key} is not false")
    net = report.get("network_and_credential_boundary") or {}
    for key in (
        "network_contacted",
        "credential_read",
        "credential_embedded",
        "remote_written",
        "artifact_rebuilt",
    ):
        if net.get(key) is not False:
            errors.append(f"network/credential boundary {key} is not false")
    cascade = report.get("wave24_exact_finalhead_cascade")
    if require_wave24_cascade:
        if not isinstance(cascade, dict):
            errors.append("wave-24 exact-final-head cascade section is absent or not an object")
        else:
            errors += validate_wave24_cascade(cascade)
    elif cascade is not None:
        errors.append("an internal single-head measurement unexpectedly carries the wave-24 cascade")
    cascade25 = report.get("wave25_exact_finalhead_green_cascade")
    if require_wave25_cascade:
        if not isinstance(cascade25, dict):
            errors.append("wave-25 exact-final-head green cascade section is absent or not an object")
        else:
            errors += validate_wave25_cascade(cascade25)
    elif cascade25 is not None:
        errors.append("an internal single-head measurement unexpectedly carries the wave-25 cascade")
    if scan_secrets(report):
        errors.append("credential-shaped material appears in the report")
    return errors


def fmt_bool(value: bool) -> str:
    return "yes" if value else "no"


def md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|")


def render(report: dict[str, Any]) -> str:
    rel = report["relation"]
    source = report["artifact_source_reading"]["source_commit"]
    head = report["exact_final_head"]["commit"]
    counts = rel["changed_path_count_by_release_order_class"]
    count_text = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "none"
    if rel["alignment_state"] == "d107_source_aligned_but_not_exact_final_head_bytes":
        verdict_text = (
            f"Both release indexes stored at exact final head `{head}` name ancestor source commit "
            f"`{source}`. The head descends from that source, and the D107 source digests are equal. "
            + (
                "The packaged input trees are not identical."
                if not rel["packaged_tree_digest"]["equal"]
                else "The packaged input trees are identical, but the artifact identity metadata still names the ancestor commit rather than the final head."
            )
        )
        reading_text = (
            "This means the ancestor-source label is explained by the release fixed-point design; it does **not** "
            "make the committed artifacts exact-final-head publication evidence."
        )
    else:
        verdict_text = (
            f"The measured relation between exact final head `{head}` and artifact source `{source}` "
            "does not satisfy the D107 source-alignment conditions. This is negative alignment evidence."
        )
        reading_text = (
            "This means the ancestor-source label is not explained away by the release fixed-point design in this measurement."
        )
    lines = [
        "# Exact-final-head alignment of the release/HF artifacts",
        "",
        "Generated by `scripts/release_exact_finalhead_alignment.py` (D308, deepened by D322). This is post hoc evidence engineering. It validates nothing, rebuilds nothing, uploads nothing and decides nothing.",
        "",
        "## Verdict",
        "",
        f"**{rel['alignment_state']}**. {verdict_text}",
        "",
        reading_text + " `make release-order` and `make release-closure-check` remain the only release-order authorities.",
        "",
        "## Measured relation",
        "",
        "| measurement | value |",
        "|---|---|",
        f"| exact final head | `{head}` |",
        f"| artifact source commit | `{source}` |",
        f"| source is ancestor of final head | {fmt_bool(rel['source_is_ancestor_of_exact_final_head'])} |",
        f"| commits from source to final head | {rel['commit_count_from_source_to_exact_final_head']} |",
        f"| D107 source digests equal | {fmt_bool(rel['d107_source_digest']['equal'])} |",
        f"| packaged-tree digests equal | {fmt_bool(rel['packaged_tree_digest']['equal'])} |",
        f"| changed paths | {rel['changed_path_count']} |",
        f"| changed packaged paths | {rel['changed_packaged_path_count']} |",
        f"| changed `release/` index paths | {rel['changed_release_index_path_count']} |",
        f"| changed-path classes | {count_text} |",
        "",
        "## Why source alignment and byte exactness differ",
        "",
        report["evidence_meaning"]["why_byte_exactness_is_separate"],
        "",
        "The changed packaged paths are:",
        "",
    ]
    for row in report["changed_paths"]:
        if row["packaged_by_build_release"]:
            lines.append(
                f"- `{row['path']}` — class `{row['release_order_class']}`, bundle `{row['bundle_if_packaged']}`"
            )
    lines += [
        "",
        "## Claim boundary",
        "",
        "| claim | generated status |",
        "|---|---|",
    ]
    for key, row in sorted(report["claim_boundary"].items()):
        lines.append(f"| `{key}` | {row['status']} |")

    cascade = report.get("wave24_exact_finalhead_cascade")
    if cascade:
        crel = cascade["relation"]
        csource = cascade["artifact_source_reading"]["source_commit"]
        chead = cascade["exact_final_head"]["commit"]
        chain = cascade["commit_cascade"]
        agreement = cascade["cross_artifact_agreement"]
        lines += [
            "",
            "## Wave-23 ff474 cascade deepening (D322)",
            "",
            "This section reads immutable git objects and the proof/publication artifacts stored inside the wave-23 integrated final head. It is additive alignment evidence only: it does not validate that head, rebuild the release, refresh a proof, choose a tag, authorize an owner action or upload anything.",
            "",
            "| measurement | value |",
            "|---|---|",
            f"| wave-23 exact final head | `{chead}` |",
            f"| ancestor source named by both indexes | `{csource}` |",
            f"| source is ancestor of final head | {fmt_bool(crel['source_is_ancestor_of_exact_final_head'])} |",
            f"| D107 source digests equal | {fmt_bool(crel['d107_source_digest']['equal'])} |",
            f"| packaged-tree digests equal | {fmt_bool(crel['packaged_tree_digest']['equal'])} |",
            f"| commits from source to final head | {crel['commit_count_from_source_to_exact_final_head']} |",
            f"| changed paths | {crel['changed_path_count']} |",
            f"| changed packaged paths | {crel['changed_packaged_path_count']} |",
            f"| source movements under D107 | {len(crel['unclassified_source_movements'])} |",
            f"| single-parent cascade chain | {fmt_bool(chain['forms_single_parent_chain_from_source_to_exact_final_head'])} |",
            f"| index-layer revisit after first proof commit | {fmt_bool(chain['index_layer_revisitation_after_first_proof_commit'])} |",
            "",
            "The index-layer revisit is shown rather than hidden: one later commit refreshed `release/hf-v2.2` remote-state/upload-plan index files after the first Hugging Face proof refresh. That ordering is evidence about what was regenerated; it is not itself a release-order verdict, a validation receipt or publication evidence.",
            "",
            "### Per-commit cascade",
            "",
            "| position | commit | subject | layer counts | source movement |",
            "|---|---|---|---|---|",
        ]
        for row in chain["rows"]:
            class_text = ", ".join(
                f"{name}: {count}"
                for name, count in sorted(row["changed_path_count_by_release_order_class"].items())
            ) or "none"
            lines.append(
                f"| {row['position']} | `{row['commit']}` | {md_cell(row['subject'])} | "
                f"{md_cell(class_text)} | {fmt_bool(row['touches_source_path_under_d107'])} |"
            )
        lines += [
            "",
            "### Cross-artifact cascade agreement at the wave-23 head",
            "",
            "| agreement check | value |",
            "|---|---|",
        ]
        for key, value in sorted(agreement.items()):
            lines.append(f"| `{key}` | {fmt_bool(value)} |")
        hf = cascade["hf_builder_cascade_at_exact_final_head"]
        lines += [
            "",
            "The immutable HF builder-cascade receipt at that head has these nodes:",
            "",
            "| node | index source | measured source | stale builders | native check problems |",
            "|---|---|---|---|---|",
        ]
        for node in hf["nodes"]:
            lines.append(
                f"| `{node['name']}` | `{node['index_source_commit']}` | `{node['measured_source_commit']}` | "
                f"{len(node['stale_builders'])} | {len(node['native_bad'])} |"
            )
        pub = cascade["publication_package_at_exact_final_head"]["publication_state"]
        lines += [
            "",
            (
                "The immutable publication package at the same head states the ancestor-source "
                "clarification and keeps every owner/publication execution flag false. In particular: "
                f"owner decision {fmt_bool(pub['owner_decision_made'])}, GitHub release created "
                f"{fmt_bool(pub['github_release_created'])}, Hugging Face uploaded "
                f"{fmt_bool(pub['huggingface_uploaded'])}, upload performed "
                f"{fmt_bool(pub['upload_performed'])}, credential read "
                f"{fmt_bool(pub['credential_value_read'])}, credential embedded "
                f"{fmt_bool(pub['credential_embedded'])}, package is authorization "
                f"{fmt_bool(pub['package_is_authorization'])}."
            ),
            "",
            "This deepens the explanation of why the artifacts name `ff47424db0b7`: the wave-23 cascade was source-aligned under D107, while the packaged tree still differed and the artifact identity metadata still names the ancestor. None of that makes the committed release/HF bytes exact-final-head publication evidence.",
        ]

    cascade25 = report.get("wave25_exact_finalhead_green_cascade")
    if cascade25:
        c25rel = cascade25["relation"]
        c25head = cascade25["exact_final_head"]["commit"]
        c25source = cascade25["artifact_source_reading"]["source_commit"]
        chain25 = cascade25["commit_cascade"]
        agreement25 = cascade25["cross_artifact_agreement"]
        green = cascade25["green_validation_binding"]
        lines += [
            "",
            "## Wave-25 exact-final-head cascade after green validation (D338)",
            "",
            "This section refreshes the exact-final-head cascade/provenance for the wave-25 integrated final head after its hosted validation completed terminally green. It reads immutable git objects, the proof/publication artifacts stored inside that head, and the committed byte-stored green-validation intake binding. It is additive alignment and provenance evidence only: it does not rebuild the release, refresh a receipt slot, close release ordering or any wave, choose a tag, authorize an owner action or upload anything.",
            "",
            "| measurement | value |",
            "|---|---|",
            f"| wave-25 exact final head | `{c25head}` |",
            f"| ancestor source named by both indexes | `{c25source}` |",
            f"| source is ancestor of final head | {fmt_bool(c25rel['source_is_ancestor_of_exact_final_head'])} |",
            f"| D107 source digests equal | {fmt_bool(c25rel['d107_source_digest']['equal'])} |",
            f"| packaged-tree digests equal | {fmt_bool(c25rel['packaged_tree_digest']['equal'])} |",
            f"| alignment state | `{c25rel['alignment_state']}` |",
            f"| commits from source to final head | {c25rel['commit_count_from_source_to_exact_final_head']} |",
            f"| changed paths | {c25rel['changed_path_count']} |",
            f"| changed packaged paths | {c25rel['changed_packaged_path_count']} |",
            f"| source movements under D107 | {len(c25rel['unclassified_source_movements'])} |",
            f"| single-parent cascade chain | {fmt_bool(chain25['forms_single_parent_chain_from_source_to_exact_final_head'])} |",
            "",
            "Unlike the wave-23 measurement, the wave-25 cascade spans integration merge commits, so the single-parent-chain property is not expected; the sequence is shown as neutral evidence, not as a release-order verdict.",
            "",
            "### Terminal green hosted validation binding",
            "",
            "| measurement | value |",
            "|---|---|",
            f"| binding | `{green['path']}` |",
            f"| binding sha256 | `{green['sha256']}` |",
            f"| hosted run | `{green['run']['id']}` |",
            f"| run conclusion | `{green['run']['conclusion']}` |",
            f"| verdict | `{green['verdict']}` |",
            f"| tests verdict | `{green['tests_verdict']}` |",
            f"| failing tests | {green['failing_test_count']} |",
            f"| steps not passed | {len(green['steps_not_passed'])} |",
            f"| jobs not succeeded | {len(green['jobs_not_succeeded'])} |",
            "",
            "| tier | tests passed | tests skipped | receipt sha256 |",
            "|---|---|---|---|",
        ]
        for tier in green["tiers"]:
            lines.append(
                f"| `{tier['tier']}` | {tier['tests_passed']} | {tier['tests_skipped']} | `{tier['receipt_sha256']}` |"
            )
        lines += [
            "",
            "Every count in this table is generated by the intake machinery from the byte-stored receipt files; none is transcribed. The green validation of the exact final head does **not** make the release/HF artifacts exact-final-head publication evidence: they still name the ancestor source, nothing was rebuilt, republished, tagged or uploaded, and no owner decision exists.",
            "",
            "### Cross-artifact cascade agreement at the wave-25 head",
            "",
            "| agreement check | value |",
            "|---|---|",
        ]
        for key, value in sorted(agreement25.items()):
            lines.append(f"| `{key}` | {fmt_bool(value)} |")
        lines += [
            "",
            "### Per-commit cascade",
            "",
            "| position | commit | subject | layer counts | source movement |",
            "|---|---|---|---|---|",
        ]
        for row in chain25["rows"]:
            class_text = ", ".join(
                f"{name}: {count}"
                for name, count in sorted(row["changed_path_count_by_release_order_class"].items())
            ) or "none"
            lines.append(
                f"| {row['position']} | `{row['commit']}` | {md_cell(row['subject'])} | "
                f"{md_cell(class_text)} | {fmt_bool(row['touches_source_path_under_d107'])} |"
            )
    lines += [
        "",
        "## Owner and upload boundary",
        "",
        "No owner decision was made, no owner action is authorized, no GitHub release or tag was created, no Hugging Face upload or tag was created, no pull request was opened, and no arXiv submission was prepared or made. The network was not contacted and no credential was read or embedded.",
        "",
        "If byte-exact final-head publication artifacts are required, the operator design is to rebuild the release/HF artifacts from the chosen final head with the owning builders and then redo every dependent proof, CI and closure layer. That procedure was not executed here and is not authorization.",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(report: dict[str, Any]) -> None:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_bytes(dumps(report))
    DOC.write_text(render(report))


def check() -> list[str]:
    errors: list[str] = []
    if not REPORT.is_file():
        return [f"{REPORT_REL} is absent"]
    if not DOC.is_file():
        return [f"{DOC_REL} is absent"]
    report = json.loads(REPORT.read_text())
    errors += validate_report(report)
    try:
        rebuilt = build(report["exact_final_head"]["commit"])
    except SystemExit as exc:
        errors.append(f"rebuild failed: {exc}")
    else:
        if report != rebuilt:
            errors.append("committed JSON is not the deterministic output of the owning script")
    if DOC.read_text() != render(report):
        errors.append("Markdown is not the rendering of the committed JSON")
    if scan_secrets(DOC.read_text()):
        errors.append("credential-shaped material appears in the Markdown")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="write the generated JSON and Markdown")
    b.add_argument("--head", default=W22_FINAL_HEAD, help="full exact final-head commit id")
    sub.add_parser("check", help="validate the committed artifacts without writing")
    args = parser.parse_args(argv)
    if args.command == "build":
        write_outputs(build(args.head))
        print(f"wrote {REPORT_REL} and {DOC_REL}; nothing uploaded or decided")
        return 0
    errors = check()
    if errors:
        for error in errors:
            print(f"FAIL {error}", file=sys.stderr)
        return 1
    print("exact-final-head alignment evidence current; no upload, owner action or validation claim")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
