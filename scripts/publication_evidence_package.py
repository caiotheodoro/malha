#!/usr/bin/env python3
"""Credential-bound GitHub/Hugging Face publication evidence package (D277).

POST HOC evidence engineering. This script publishes nothing, submits nothing,
reads no credential value, writes no owner decision and creates no tag. It binds
in one machine-checked package what the committed release indexes, checksums,
provenance, offline proof and dry-run evidence already show, and it adds one
GitHub CLI dry-run probe against a loopback endpoint where nothing listens.

    uv run python scripts/publication_evidence_package.py build
    uv run python scripts/publication_evidence_package.py check

The GitHub probe uses a marked non-credential, a temporary asset tree and
``GH_HOST=127.0.0.1:9``. A nonzero exit is expected: success means the installed
CLI accepted the release-create arguments far enough to attempt the release
lookup at loopback, then the connection was refused. It does not mean GitHub
accepts the release, and it never contacts GitHub.

The operator command templates in the report are evidence, not authorization.
Execution still requires the owner, a closed release head where the repository's
release order requires one, and credentials supplied outside this repository.
The scope is GitHub Releases and the named Hugging Face dataset only. arXiv is
explicitly outside the package. Since D290 the package also finalizes the
pre-owner dry-run/not-started state, the proof reach and the GitHub/HF
release-order execution graph without copying the moving D107 verdict. D300
strengthens the owner-execution dependency proof, scoped credential handling,
rollback/consequence matrix and post-publication verification design without
performing or authorizing execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import release_ordering as ro

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/publication_evidence_package.py"
SCHEMA = "malha-publication-evidence-package/1"
DECISION = "D277"
FINALIZED_DECISION = "D290"
STRENGTHENED_DECISION = "D300"
REPORT_REL = "results/release/publication_evidence_package.json"
DOC_REL = "docs/PUBLICATION_EVIDENCE_PACKAGE.md"
REPORT = ROOT / REPORT_REL
DOC = ROOT / DOC_REL
MARK = "malha-marked-token-not-a-credential"
GH_INDEX = "release/v22-exploratory"
HF_INDEX = "release/hf-v2.2"
HF_OFFLINE = "results/release/hf_offline_proof.json"
HF_CROSS_GZIP = "results/release/hf_cross_gzip.json"
HF_CASCADE = "results/release/hf_builder_cascade.json"
HF_VIEWER = "results/release/hf_viewer_loadability.json"
GH_REPO = "caiotheodoro/malha"
HF_REPO = "caiotheodoro/malha-benchmark"
PROBE_TAG = "w20-evidence-dry-run-not-a-release"
OWNER_TAG_PLACEHOLDER = "<OWNER-CHOSEN-TAG>"
# The D107 order as this package integrates it. Current-mode validation and the
# tests compare the generated order with scripts/release_ordering.py; the static
# integrity check compares the snapshot with this schema-level expectation only.
EXPECTED_D107_LAYERS = ("index", "preflight", "cross_gzip", "offline_proof", "ci")

# Byte-pinned inputs are the object of the package: this script and the committed
# release index files whose checksums/provenance it binds. Evidence generated in a
# later D107 closure phase is read semantically but deliberately not byte-pinned;
# pinning it inside this source-path artifact would recreate the fixed-point defect
# that D262 documents for release/closure followers.
PINNED_INPUTS = (
    SCRIPT,
    f"{GH_INDEX}/RELEASE.json",
    f"{GH_INDEX}/SHA256SUMS",
    f"{GH_INDEX}/README.md",
    f"{GH_INDEX}/BUILDINFO.json",
    f"{HF_INDEX}/MANIFEST.json",
    f"{HF_INDEX}/VERSIONS.json",
    f"{HF_INDEX}/UPLOAD_PLAN.json",
    f"{HF_INDEX}/UPLOAD_PLAN.md",
    f"{HF_INDEX}/REMOTE_STATE.json",
    f"{HF_INDEX}/SHA256SUMS",
    f"{HF_INDEX}/README.md",
    f"{HF_INDEX}/BUILDINFO.json",
)
SEMANTIC_INPUTS = (
    "Makefile",
    "docs/HF_UPLOAD_RUNBOOK.md",
    "docs/RELEASE_ORDERING.md",
    "scripts/release_ordering.py",
    HF_OFFLINE,
    HF_CROSS_GZIP,
    HF_CASCADE,
    HF_VIEWER,
    "docs/HF_OFFLINE_PROOF.md",
    "docs/HF_CROSS_GZIP.md",
    "docs/HF_BUILDER_CASCADE.md",
    "docs/HF_VIEWER_LOADABILITY.md",
)
INPUTS = PINNED_INPUTS

SECRET_SHAPE = re.compile(
    r"\bhf_[A-Za-z0-9]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canon(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode()


def read_bytes(rel: str) -> bytes:
    return (ROOT / rel).read_bytes()


def read_json(rel: str) -> Any:
    return json.loads(read_bytes(rel))


def input_hashes() -> dict[str, str | None]:
    return {rel: sha256(read_bytes(rel)) if (ROOT / rel).is_file() else None for rel in INPUTS}


def git_ancestor(ancestor: str) -> bool | None:
    proc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, "HEAD"],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    if proc.returncode not in (0, 1):
        return None
    return proc.returncode == 0


def parse_sha256sums(raw: bytes) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in raw.decode().splitlines():
        digest, sep, path = line.partition("  ")
        if sep and re.fullmatch(r"[0-9a-f]{64}", digest):
            out[path] = digest
    return out


def aggregate_digest(rows: list[dict[str, str]]) -> str:
    packed = "".join(f"{row['path']}\0{row['sha256']}\0" for row in rows).encode()
    return sha256(packed)


def github_assets(rel: dict[str, Any], sums: dict[str, str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    bundle_by_archive = {b["archive"]: b for b in rel["bundles"]}
    for path, digest in sums.items():
        row: dict[str, Any] = {
            "path": path,
            "sha256": digest,
            "checksum_provenance": f"{GH_INDEX}/SHA256SUMS",
        }
        if path in bundle_by_archive:
            b = bundle_by_archive[path]
            row.update(
                {
                    "bytes": b["bytes"],
                    "tar_sha256": b["tar_sha256"],
                    "n_files": b["n_files"],
                    "n_symlinks": b["n_symlinks"],
                    "role": "bundle",
                }
            )
        elif path == rel["snapshot"]["archive"]:
            s = rel["snapshot"]
            row.update(
                {
                    "bytes": s["bytes"],
                    "tar_sha256": s["tar_sha256"],
                    "n_files": s["n_files"],
                    "n_symlinks": s["n_symlinks"],
                    "role": "snapshot_archive",
                }
            )
        elif path == rel["snapshot"]["manifest"]["path"]:
            row.update(
                {
                    "bytes": rel["snapshot"]["manifest"]["bytes"],
                    "role": "snapshot_manifest",
                }
            )
        elif path == "FILES.sha256":
            row.update({"bytes": rel["files_listing"]["bytes"], "role": "file_checksum_listing"})
        elif path == "RELEASE.json":
            row.update({"role": "release_manifest"})
        rows.append(row)
    rows.append(
        {
            "path": "SHA256SUMS",
            "sha256": sha256(read_bytes(f"{GH_INDEX}/SHA256SUMS")),
            "bytes": (ROOT / GH_INDEX / "SHA256SUMS").stat().st_size,
            "role": "release_checksums",
            "checksum_provenance": (
                "the committed index copy; a checksum file cannot list its own digest inside itself"
            ),
        }
    )
    return rows


def github_command(tag: str, assets: list[dict[str, Any]]) -> list[str]:
    return [
        "gh",
        "release",
        "create",
        tag,
        "--repo",
        GH_REPO,
        "--target",
        github_release()["source"]["commit"],
        "--title",
        "malha v22-exploratory",
        "--notes-file",
        "README.md",
        *[row["path"] for row in assets],
    ]


def github_release() -> dict[str, Any]:
    return read_json(f"{GH_INDEX}/RELEASE.json")


def github_cli_probe(assets: list[dict[str, Any]]) -> dict[str, Any]:
    """Run the real GitHub CLI against loopback with a marked non-credential.

    The temporary directory contains zero-length files at the exact asset paths;
    the probe stops at the release lookup before any upload. The evidence is
    argument acceptance and credential containment, not server acceptance.
    """
    if shutil.which("gh") is None:
        return {
            "measured": False,
            "reason": "the gh executable is not installed on this machine",
            "uploaded": False,
            "external_network": False,
        }
    version = subprocess.run(
        ["gh", "--version"], check=False, capture_output=True, text=True, timeout=10
    ).stdout.splitlines()[0]
    with tempfile.TemporaryDirectory(prefix="malha-gh-publication-probe-") as td:
        work = Path(td)
        (work / "README.md").write_bytes(read_bytes(f"{GH_INDEX}/README.md"))
        for row in assets:
            p = work / row["path"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        argv = github_command(PROBE_TAG, assets)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(work / "home"),
            "XDG_CONFIG_HOME": str(work / "config"),
            "GH_TOKEN": MARK,
            "GH_HOST": "127.0.0.1:9",
            "GIT_TERMINAL_PROMPT": "0",
            "NO_COLOR": "1",
        }
        (work / "home").mkdir()
        proc = subprocess.run(
            argv,
            cwd=work,
            env=env,
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        combined = proc.stdout + proc.stderr
        accepted = (
            proc.stderr.startswith("error checking for existing release:")
            and "https://127.0.0.1:9/api/v3/repos/caiotheodoro/malha/releases/tags/" in proc.stderr
            and "connect: connection refused" in proc.stderr
            and "unknown flag" not in proc.stderr.lower()
            and "usage:" not in proc.stderr.lower()
        )
        return {
            "measured": True,
            "cli_version": version,
            "probe_tag": PROBE_TAG,
            "probe_tag_is_a_release_tag_choice": False,
            "argv": argv,
            "endpoint": "https://127.0.0.1:9",
            "external_network": False,
            "loopback_only": True,
            "exit": proc.returncode,
            "arguments_accepted_before_release_lookup": accepted,
            "connection_refused_at_loopback": "connect: connection refused" in proc.stderr,
            "release_created": False,
            "asset_uploaded": False,
            "uploaded": False,
            "marked_token_in_output": MARK in combined,
            "stderr_first_line": proc.stderr.splitlines()[0] if proc.stderr.splitlines() else "",
            "asset_files_were_zero_length_placeholders": True,
            "does_not_show": (
                "GitHub acceptance, tag availability, real asset readability or token scope; "
                "the probe stopped at a refused loopback connection"
            ),
        }


def hf_credential_need(index: int) -> str:
    if index == 0:
        return "any valid Hugging Face token; identifies the account"
    if index in (1, 2, 3):
        return "a token with write scope on caiotheodoro/malha-benchmark only, preferably fine-grained"
    return "no credential for the public download round trip"


def hf_steps(plan: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "index": i,
            "what": step["what"],
            "command": step["command"],
            "credential_needed": hf_credential_need(i),
            "writes_remote": i in (1, 2, 3),
            "owner_execution_only": True,
        }
        for i, step in enumerate(plan["steps"])
    ]


def upload_plan_finalization(hf_plan: dict[str, Any]) -> dict[str, Any]:
    """The terminal state of the pre-owner evidence: dry-run and not started.

    `not_started` is the correct state of a release whose bytes are absent from the
    remote. It is not an upload failure, and this function does not try to advance it:
    only the owner can execute the already-planned commands with a credential supplied
    outside the repository.
    """
    cli = hf_plan.get("cli_check") or {}
    return {
        "state_label": "dry_run_not_started_owner_action_required",
        "state_is_finalized_as_evidence": True,
        "finalized_means": [
            "the committed upload plan is internally bound to the committed indexes",
            "the dry-run/proof evidence is bounded by the proof matrix in this package",
            "the next execution transition is owner action after the release-order gate; a failed freshness check reopens packaging",
        ],
        "finalized_does_not_mean": [
            "the hub or GitHub accepts the commands",
            "the credential has the needed scope",
            "the owner has decided to publish",
            "the release head is closed",
            "the remote state is live rather than the committed observation",
        ],
        "not_started_is_not_a_failed_upload": True,
        "credentials_absent_is_a_stop_condition_not_a_defect": True,
        "credential_absence_scope": (
            "the committed HF plan was written with no credential present; whether one is "
            "present now is machine-local and is answered only by the upload gate"
        ),
        "huggingface": {
            "mode": hf_plan["mode"],
            "remote_state": hf_plan["remote_state"],
            "uploaded": hf_plan["uploaded"],
            "remote_observed": hf_plan["remote_observed"],
            "blocker_count": len(hf_plan["blockers"]),
            "credentials_present_when_planned": hf_plan["credentials"]["present"],
            "credential_sources_when_planned": list(hf_plan["credentials"]["sources"]),
            "cli_all_arguments_accepted_at_loopback": cli.get("all_accepted"),
            "execution_requires": [
                "the owner chooses to publish the dataset",
                "the release-order closure checks pass at the intended head",
                "a scoped HF credential is present outside the repository",
                "the live remote still matches the committed observation",
            ],
        },
        "github": {
            "state": "template_not_started_owner_tag_and_decision_required",
            "release_created": False,
            "asset_uploaded": False,
            "tag_chosen": False,
            "probe_is_loopback_only": True,
            "execution_requires": [
                "the owner chooses to create the release",
                "the owner chooses the release tag",
                "the release-order closure checks pass at the intended head",
                "a scoped GitHub credential is present outside the repository",
            ],
        },
    }


def proof_matrix() -> list[dict[str, Any]]:
    """What each piece of publication evidence proves, and what it cannot prove."""
    return [
        {
            "id": "hf_index_checksum_binding",
            "artifact": f"{HF_INDEX}/MANIFEST.json",
            "evidence_kind": "offline checksum and manifest binding",
            "supports": [
                "which bytes the committed HF index names",
                "whether a rebuilt folder is the indexed folder",
            ],
            "does_not_support": ["remote integrity", "hub acceptance", "credential scope"],
        },
        {
            "id": "hf_offline_package_proof",
            "artifact": HF_OFFLINE,
            "evidence_kind": "independent audit, second-clone rebuild and dry-run replay",
            "supports": [
                "the audited folder agreed with the committed index at the measured commit",
                "the replayed dry run changed no hub and carried no credential",
            ],
            "does_not_support": [
                "live remote state",
                "acceptance by the real hub",
                "the two residual not-caught attack rows",
            ],
        },
        {
            "id": "hf_cli_loopback_syntax",
            "artifact": f"{HF_INDEX}/UPLOAD_PLAN.json",
            "evidence_kind": "pinned CLI syntax check at a dead loopback endpoint",
            "supports": ["the planned HF commands parse under the pinned CLI"],
            "does_not_support": ["hub acceptance", "token scope", "upload success"],
        },
        {
            "id": "hf_remote_observation",
            "artifact": f"{HF_INDEX}/REMOTE_STATE.json",
            "evidence_kind": "public unauthenticated observation committed with the plan",
            "supports": ["the public HF remote state at the committed observation time"],
            "does_not_support": ["the remote state now", "write permission"],
        },
        {
            "id": "github_asset_checksum_binding",
            "artifact": f"{GH_INDEX}/SHA256SUMS",
            "evidence_kind": "offline checksum binding of release assets",
            "supports": ["which asset bytes the committed GitHub release index names"],
            "does_not_support": ["GitHub release existence", "asset availability", "token scope"],
        },
        {
            "id": "github_cli_loopback_probe",
            "artifact": REPORT_REL,
            "evidence_kind": "GitHub CLI argument probe at a refused loopback endpoint",
            "supports": ["the assembled gh release command reaches release lookup argument validation"],
            "does_not_support": ["GitHub acceptance", "tag availability", "token scope"],
        },
        {
            "id": "d107_release_order_position",
            "artifact": "scripts/release_ordering.py",
            "evidence_kind": "dependency-position proof",
            "supports": [
                "this package is downstream evidence, not a closure layer",
                "execution is gated by the release-order authority",
            ],
            "does_not_support": ["a closed head", "validation receipt freshness", "permission to publish"],
        },
    ]


def integrated_release_order(
    hf_plan: dict[str, Any], gh_operator_argv: list[str]
) -> dict[str, Any]:
    """The partial execution order across GitHub and HF, without choosing publication.

    There is deliberately no edge between the two target branches. They share the
    closure, freshness and owner gates; neither remote publication is evidence for the
    other. The DAG is an operator plan, not a decision to run it.
    """
    package_paths = (REPORT_REL, DOC_REL)
    nodes = [
        {
            "id": "owner_authorization",
            "kind": "human_gate",
            "depends_on": [],
            "writes_remote": False,
            "satisfied": False,
            "not_a_decision_record": True,
            "required_missing_choices": [
                "whether each target is published at all",
                "the GitHub release tag",
                "operator identity and credential-scope attestation outside the repository",
            ],
        },
        {
            "id": "release_order_closed",
            "kind": "machine_gate",
            "depends_on": [],
            "writes_remote": False,
            "commands": ["make release-order", "make release-closure-check"],
            "passes_only_when": "HEAD is closed and the closure record is about its contents",
        },
        {
            "id": "package_freshness",
            "kind": "machine_gate",
            "depends_on": [],
            "writes_remote": False,
            "commands": [
                "uv run python scripts/publication_evidence_package.py check --current",
                "make hf-readiness",
                "make hf-readiness-attacks",
                "make hf-offline-proof-check",
                "make hf-cross-gzip-check",
            ],
        },
        {
            "id": "github_credential_scope_gate",
            "kind": "owner_credential_gate",
            "depends_on": ["owner_authorization"],
            "writes_remote": False,
            "satisfied": False,
            "not_a_decision_record": True,
            "credential_sources_allowed": ["GH_TOKEN", "GITHUB_TOKEN"],
            "credential_value_read": False,
            "service_scope_is_not_preproved": True,
            "required_outside_the_repository": [
                "a credential limited to the release/asset capability needed for caiotheodoro/malha",
                "the owner's scope attestation outside this repository",
            ],
        },
        {
            "id": "hf_credential_scope_gate",
            "kind": "owner_credential_gate",
            "depends_on": ["owner_authorization"],
            "writes_remote": False,
            "satisfied": False,
            "not_a_decision_record": True,
            "credential_sources_allowed": [
                "HF_TOKEN",
                "HUGGING_FACE_HUB_TOKEN",
                "the Hugging Face CLI token file",
            ],
            "credential_value_read": False,
            "service_scope_is_not_preproved": True,
            "required_outside_the_repository": [
                "a credential limited to writing caiotheodoro/malha-benchmark",
                "the owner's scope attestation outside this repository",
            ],
        },
        {
            "id": "github_materialize_verify",
            "kind": "local_build_gate",
            "depends_on": ["owner_authorization", "release_order_closed", "package_freshness"],
            "writes_remote": False,
            "commands": [
                "uv run python scripts/build_release.py build --ref "
                + hf_plan["source_commit"]
                + " --out dist/release",
                (
                    "uv run python scripts/build_release.py verify --dir dist/release "
                    f"--index {GH_INDEX}"
                ),
            ],
        },
        {
            "id": "github_execute",
            "kind": "owner_remote_execution",
            "depends_on": ["github_materialize_verify", "github_credential_scope_gate"],
            "writes_remote": True,
            "command_argv_template": gh_operator_argv,
            "credential_sources_allowed": ["GH_TOKEN", "GITHUB_TOKEN"],
            "not_executed_here": True,
        },
        {
            "id": "github_post_verify",
            "kind": "post_execution_verification",
            "depends_on": ["github_execute"],
            "writes_remote": False,
            "commands": [
                "download every release asset into an empty directory",
                "run sha256sum -c SHA256SUMS there",
                "compare RELEASE.json and the asset list with this package's checksum binding",
            ],
        },
        {
            "id": "hf_upload_gate",
            "kind": "machine_gate",
            "depends_on": ["owner_authorization", "release_order_closed", "package_freshness"],
            "writes_remote": False,
            "commands": ["make hf-upload-gate"],
            "exit_3_means_ready_without_a_credential": True,
        },
        {
            "id": "hf_execute",
            "kind": "owner_remote_execution",
            "depends_on": ["hf_upload_gate", "hf_credential_scope_gate"],
            "writes_remote": True,
            "command": "make hf-publish",
            "planned_step_count": len(hf_plan["steps"]),
            "not_executed_here": True,
        },
        {
            "id": "hf_post_verify",
            "kind": "post_execution_verification",
            "depends_on": ["hf_execute"],
            "writes_remote": False,
            "commands": [
                "read release/hf-v2.2/UPLOAD_RECEIPT.json and require uploaded=true",
                "require state_after=complete and round_trip_checked=true",
                "inspect the public dataset page and viewer as the runbook requires",
            ],
        },
    ]
    edges = sorted((dep, node["id"]) for node in nodes for dep in node["depends_on"])
    return {
        "authority": {
            "verdict_command": "make release-order",
            "closure_check_command": "make release-closure-check",
            "verdict_is_not_copied_into_this_package": True,
            "why_not_copied": (
                "the verdict depends on HEAD, hosted receipts and uncommitted state; copying it "
                "into a committed artifact would falsely freeze a moving release-order fact"
            ),
        },
        "package_position": {
            "paths": {path: ro.layer_of(path) for path in package_paths},
            "in_proof_downstream": all(path in ro.PROOF_DOWNSTREAM for path in package_paths),
            "is_not_a_closure_layer": True,
            "why": (
                "the package binds proof and operator evidence after the offline-proof layer; "
                "treating its regeneration as source movement would make the D107 fixed point circular"
            ),
        },
        "d107_layer_order": [
            {
                "index": i,
                "layer": name,
                "written_by": step,
                "may_name": may_name,
            }
            for i, (name, _prefixes, _exact, step, may_name) in enumerate(ro.LAYERS)
        ],
        "execution_dag": {
            "partial_order_not_a_target_choice": True,
            "independent_target_branches_after_common_gates": True,
            "no_github_huggingface_order_edge": True,
            "nodes": nodes,
            "edges": [[a, b] for a, b in edges],
        },
        "stop_conditions": [
            "any common gate fails",
            "the owner authorization template is still all-null",
            "a credential is absent, overbroad, on a command line, or written to the repository",
            "a live remote differs from the committed observation",
            "a target outside GitHub Releases and the named HF dataset is requested",
        ],
    }


def dag_edges(nodes: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {(dep, node["id"]) for node in nodes for dep in node.get("depends_on", [])}


def reachable(edges: set[tuple[str, str]], start: str) -> set[str]:
    seen = set()
    todo = [start]
    while todo:
        node = todo.pop()
        if node in seen:
            continue
        seen.add(node)
        todo.extend(b for a, b in edges if a == node)
    return seen


def dependency_ancestors(nodes: list[dict[str, Any]], node_id: str) -> set[str]:
    """Every transitive prerequisite of ``node_id`` in the conjunctive DAG."""
    by_id = {node["id"]: node for node in nodes}
    seen: set[str] = set()

    def visit(nid: str) -> None:
        for dep in by_id[nid].get("depends_on", []):
            if dep not in seen:
                seen.add(dep)
                visit(dep)

    visit(node_id)
    return seen


def dependency_order(nodes: list[dict[str, Any]], node_id: str) -> list[str]:
    """A prerequisites-before-dependents listing of the transitive closure."""
    by_id = {node["id"]: node for node in nodes}
    wanted = dependency_ancestors(nodes, node_id)
    order: list[str] = []
    finished: set[str] = set()

    def visit(nid: str) -> None:
        if nid in finished:
            return
        for dep in by_id[nid].get("depends_on", []):
            if dep in wanted:
                visit(dep)
        finished.add(nid)
        if nid in wanted:
            order.append(nid)

    visit(node_id)
    return order


def owner_execution_dependency_proof(roi: dict[str, Any]) -> dict[str, Any]:
    """Machine-checkable dependency proof for the two owner-execution branches.

    This is a proof about the package's partial order. It is not a proof that the
    owner chose anything, that a credential is scoped correctly, or that a service
    accepted or will accept a command.
    """
    nodes = roi["execution_dag"]["nodes"]
    rows = []
    specs = [
        {
            "target": "github_release",
            "execution_node": "github_execute",
            "verification_node": "github_post_verify",
            "required_gate_ancestors": [
                "owner_authorization",
                "release_order_closed",
                "package_freshness",
                "github_materialize_verify",
                "github_credential_scope_gate",
            ],
            "branch_specific_gate_meaning": (
                "the release directory was materialized from the indexed source commit, "
                "verified against the committed GitHub index, and paired with the explicit "
                "scoped-credential gate"
            ),
        },
        {
            "target": "huggingface_dataset",
            "execution_node": "hf_execute",
            "verification_node": "hf_post_verify",
            "required_gate_ancestors": [
                "owner_authorization",
                "release_order_closed",
                "package_freshness",
                "hf_upload_gate",
                "hf_credential_scope_gate",
            ],
            "branch_specific_gate_meaning": (
                "make hf-upload-gate passed and the explicit scoped-credential gate holds; "
                "the upload gate's exit-3 path means ready but without a credential, so "
                "execution remains stopped"
            ),
        },
    ]
    by_id = {node["id"]: node for node in nodes}
    for spec in specs:
        execution = spec["execution_node"]
        verification = spec["verification_node"]
        ancestors = dependency_ancestors(nodes, execution)
        missing = [x for x in spec["required_gate_ancestors"] if x not in ancestors]
        rows.append(
            {
                "target": spec["target"],
                "execution_node": execution,
                "execution_writes_remote": by_id[execution].get("writes_remote"),
                "execution_not_executed_here": by_id[execution].get("not_executed_here"),
                "required_gate_ancestors": spec["required_gate_ancestors"],
                "dependency_closure_topological_order": dependency_order(nodes, execution),
                "missing_required_gate_ancestors": missing,
                "required_gates_are_proven_preconditions": not missing,
                "branch_specific_gate_meaning": spec["branch_specific_gate_meaning"],
                "verification_node": verification,
                "verification_is_downstream_of_execution": execution
                in dependency_ancestors(nodes, verification),
                "proof_steps": [
                    "depends_on is conjunctive: a node may start only after every listed dependency holds",
                    f"{execution} has the direct dependencies recorded in the execution DAG",
                    "recursive dependency closure contains every common and branch-specific gate named above",
                    "the owner_authorization node is unsatisfied in this package and is not a decision record",
                    "therefore this package itself supplies no lawful transition into remote execution",
                ],
            }
        )
    return {
        "proof_kind": "structural dependency-closure proof over the package execution DAG",
        "generated_from": "release_order_integration.execution_dag",
        "depends_on_is_conjunctive": True,
        "proof_is_about_the_operator_plan_not_service_behavior": True,
        "all_remote_execution_gated": all(row["required_gates_are_proven_preconditions"] for row in rows),
        "target_proofs": rows,
        "independent_target_boundary": (
            "proving one target's dependencies does not execute or verify the other target; "
            "there is no GitHub/HF execution-order edge"
        ),
        "not_proved": [
            "that the owner has decided or will decide to publish either target",
            "that a credential exists now, has minimum scope, or is accepted by a service",
            "that the release ordering is closed at any particular future head",
            "that GitHub or Hugging Face will accept the planned remote operations",
            "that a successful upload cannot be copied, cached or mirrored outside the services",
        ],
    }


def scoped_credential_handling_plan() -> dict[str, Any]:
    """Scoped credential handling design; it carries and reads no credential value."""
    prohibited_sources = [
        "command-line arguments",
        "repository files or generated artifacts",
        "shell history or shared shell startup files",
        "process-wide environment of an agent",
        "log messages, receipts or provenance records",
    ]
    return {
        "plan_is_not_a_credential_or_scope_attestation": True,
        "credential_values_are_never_read_or_recorded_by_this_package": True,
        "credentials_absent_in_the_committed_hf_plan_is_a_stop_condition": True,
        "credential_absence_evidence": {
            "committed_hf_plan_expected": "credentials.present is false and credentials.sources is empty",
            "package_and_rendering_must_pass_credential_shape_scan": True,
            "github_probe_uses_marked_noncredential_at_loopback": True,
            "not_a_live_machine_or_owner_environment_scan": True,
        },
        "common_controls": {
            "transmission": "environment variable or service CLI credential store only",
            "lifetime": "created for the operation and revoked or rotated afterward at owner discretion",
            "visibility": "one child process at a time; never printed, echoed or committed",
            "prohibited_sources": prohibited_sources,
            "redaction_rule": (
                "if credential-shaped material appears in any output, stop, do not copy the "
                "output, rotate the credential outside the repository, and record only the incident class"
            ),
            "scope_authority": (
                "token configuration pages and service responses may inform the owner; only the "
                "service's behavior at execution is authoritative"
            ),
        },
        "github_release": {
            "target_repository": GH_REPO,
            "execution_dag_gate": "github_credential_scope_gate",
            "minimum_scoped_capability": (
                "create one release and upload its assets in this repository only; on a "
                "fine-grained GitHub token this means no broader repository, organization, "
                "workflow, package or administration capability than release/asset writing requires"
            ),
            "permitted_sources": ["GH_TOKEN", "GITHUB_TOKEN"],
            "prohibited_sources": prohibited_sources,
            "forbidden_capability_examples": [
                "all-repositories or organization-wide write access",
                "repository administration or deletion",
                "workflow or Actions modification",
                "package/container write unrelated to the release assets",
                "a long-lived broad token reused for both GitHub and Hugging Face",
            ],
            "injection_design": {
                "method": "owner exports the credential only in the shell that runs the release command",
                "never_on_command_line": True,
                "child_environment_allowlist": ["GH_TOKEN", "GITHUB_TOKEN"],
                "working_directory_is_materialized_release_directory": True,
            },
            "pre_execution_scope_questions_for_owner": [
                "is the credential limited to caiotheodoro/malha?",
                "can it create releases and upload assets but not administer the repository?",
                "was it created for this operation rather than reused broadly?",
            ],
        },
        "huggingface_dataset": {
            "target_repository": HF_REPO,
            "repo_type": "dataset",
            "execution_dag_gate": "hf_credential_scope_gate",
            "minimum_scoped_capability": (
                "write only the caiotheodoro/malha-benchmark dataset repository, preferably "
                "through a fine-grained Hugging Face token"
            ),
            "permitted_sources": [
                "HF_TOKEN",
                "HUGGING_FACE_HUB_TOKEN",
                "the Hugging Face CLI token file",
            ],
            "prohibited_sources": prohibited_sources,
            "forbidden_capability_examples": [
                "write access to unrelated repositories or the whole account where a narrower token is available",
                "organization administration",
                "a credential committed to the CLI token file on a shared machine after execution",
                "a long-lived broad token reused for both GitHub and Hugging Face",
            ],
            "injection_design": {
                "method": "environment variable or the HF CLI token file, chosen by the owner outside the repository",
                "never_on_command_line": True,
                "upload_gate_refuses_and_uploads_nothing_without_a_credential": True,
                "run_directory_is_the_built_hf_folder_not_the_repository_root": True,
            },
            "pre_execution_scope_questions_for_owner": [
                "is the credential limited to caiotheodoro/malha-benchmark?",
                "does it avoid unrelated repository and account administration scope?",
                "will any CLI token file be removed or the token rotated after the operation?",
            ],
        },
    }


def rollback_consequence_matrix() -> dict[str, Any]:
    """Consequence and containment design for partial/failed owner execution.

    The rows are a decision-support matrix, not authorization and not a claim that
    rollback can restore the pre-publication world. Public bytes may have been copied
    or cached; service deletion semantics are authoritative and are not pre-proved here.
    """
    rows = [
        {
            "id": "github_stopped_before_execution",
            "target": "github_release",
            "execution_stage": "stopped before gh release create",
            "detection_design": ["no owner execution record exists and preflight stops"],
            "remote_effect": "no release operation was attempted by this plan",
            "immediate_consequence": "no rollback is needed",
            "owner_only_containment_options": ["remain stopped; preserve the failed preflight output"],
            "rollback_or_repair_limits": ["this says nothing about releases created outside this plan"],
            "residual_consequence_if_contained": "none attributable to this plan",
            "evidence_to_capture_before_any_action": ["the failing preflight command and exit status"],
        },
        {
            "id": "github_release_created_before_asset_upload",
            "target": "github_release",
            "execution_stage": "release object exists but no asset upload completed",
            "detection_design": [
                "release lookup for the owner-chosen tag succeeds",
                "the exact asset-set comparison is missing every bound asset",
            ],
            "remote_effect": "a public release shell and possibly a service-created release tag exist",
            "immediate_consequence": "users can see a release that does not carry the intended evidence bytes",
            "owner_only_containment_options": [
                "capture the release state first, then the owner may delete or correct the release using GitHub's owner interface"
            ],
            "rollback_or_repair_limits": [
                "deleting a release need not delete the underlying git tag",
                "an independent tag deletion is outside this package and would be a separate owner action",
                "copies or caches outside GitHub cannot be recalled by this plan",
            ],
            "residual_consequence_if_contained": "the tag or external copies can remain even when the release is removed",
            "evidence_to_capture_before_any_action": [
                "release identity, target commit, asset list and timestamps",
                "the command exit status and redacted stderr/stdout class",
            ],
        },
        {
            "id": "github_partial_or_wrong_assets",
            "target": "github_release",
            "execution_stage": "release exists with missing, extra or digest-mismatched assets",
            "detection_design": [
                "exact asset names differ from the committed SHA256SUMS binding",
                "sha256sum -c fails in the post-publication download directory",
            ],
            "remote_effect": "some incorrect or incomplete release bytes are public",
            "immediate_consequence": "the release is not publication evidence for the committed index",
            "owner_only_containment_options": [
                "capture the mismatch first, then the owner may replace affected assets or delete/recreate the release"
            ],
            "rollback_or_repair_limits": [
                "asset replacement does not erase copies already downloaded",
                "a corrected release is a new publication state, not proof that the bad state never existed",
            ],
            "residual_consequence_if_contained": "incorrect bytes may persist in external copies or caches",
            "evidence_to_capture_before_any_action": [
                "the downloaded mismatched asset list and digest failures",
                "the committed aggregate digest used for comparison",
            ],
        },
        {
            "id": "github_wrong_tag_or_target",
            "target": "github_release",
            "execution_stage": "release is created under an unintended tag or target commit",
            "detection_design": [
                "the owner-chosen tag placeholder was substituted incorrectly",
                "the release target differs from the indexed source commit",
            ],
            "remote_effect": "the release may attribute the bytes to the wrong repository state",
            "immediate_consequence": "provenance is misleading even if every asset digest matches",
            "owner_only_containment_options": [
                "capture provenance first, then the owner may delete or correct the release metadata"
            ],
            "rollback_or_repair_limits": [
                "git tags are service-visible refs; release deletion and tag deletion are distinct owner decisions",
                "the package does not authorize independent branch or tag mutation",
            ],
            "residual_consequence_if_contained": "the mistaken association may persist in external observations",
            "evidence_to_capture_before_any_action": [
                "tag name, target commit, release URL or API identity and asset digests",
            ],
        },
        {
            "id": "hf_stopped_before_execution",
            "target": "huggingface_dataset",
            "execution_stage": "stopped before make hf-publish or before its first write step",
            "detection_design": ["the upload gate refuses or no write step runs"],
            "remote_effect": "no HF write operation was attempted by this plan",
            "immediate_consequence": "no rollback is needed",
            "owner_only_containment_options": ["remain stopped; preserve the gate refusal"],
            "rollback_or_repair_limits": ["this says nothing about writes made outside this plan"],
            "residual_consequence_if_contained": "none attributable to this plan",
            "evidence_to_capture_before_any_action": ["the upload-gate exit status and blocker list"],
        },
        {
            "id": "hf_v21_tag_created_before_upload",
            "target": "huggingface_dataset",
            "execution_stage": "the old-head v2.1 tag exists but the v2.2 upload step did not complete",
            "detection_design": [
                "the service shows the planned v2.1 tag at the pre-upload head",
                "the release state is not complete for v2.2",
            ],
            "remote_effect": "a tag was added to the existing public dataset but no complete v2.2 release exists",
            "immediate_consequence": "the old head is easier to cite, while the intended release remains absent",
            "owner_only_containment_options": [
                "capture tag state first, then the owner may leave the useful tag or remove it through the service"
            ],
            "rollback_or_repair_limits": [
                "tag deletion semantics belong to the hub",
                "the tag's prior public observation cannot be unobserved",
            ],
            "residual_consequence_if_contained": "external observers may already have seen or used the tag",
            "evidence_to_capture_before_any_action": ["tag name, target revision and remote head before any mutation"],
        },
        {
            "id": "hf_upload_committed_before_v22_tag",
            "target": "huggingface_dataset",
            "execution_stage": "the v2.2 file commit exists but the v2.2-exploratory tag or round trip did not complete",
            "detection_design": [
                "remote state reads uploaded_untagged or otherwise not complete",
                "the v2.2-exploratory tag is missing or does not resolve at the upload head",
            ],
            "remote_effect": "new public bytes and a replaced root README may already be visible",
            "immediate_consequence": "the dataset is in an untagged intermediate publication state",
            "owner_only_containment_options": [
                "capture the head first; the owner may complete the planned tag/round trip or revert through a new service-visible commit"
            ],
            "rollback_or_repair_limits": [
                "a revert commit does not erase the intermediate revision from service history",
                "the plan's upload step deletes no remote path, so old v2.1 payload paths remain; the root card is the overwritten surface",
                "copies made from the intermediate state cannot be recalled",
            ],
            "residual_consequence_if_contained": "intermediate revisions and external copies can remain citable",
            "evidence_to_capture_before_any_action": [
                "remote head, file listing, tag state, manifest digest and any partial round-trip output",
            ],
        },
        {
            "id": "github_credential_material_exposed",
            "target": "github_release",
            "execution_stage": "credential-shaped material appears before, during or after GitHub execution",
            "detection_design": [
                "a command output, log, artifact, repository diff or process listing contains credential-shaped material",
                "the marked-noncredential boundary or secret scan fails",
            ],
            "remote_effect": "the credential may be usable by anyone who observed it; no safe publication state can be inferred",
            "immediate_consequence": "stop execution and do not copy the exposing output",
            "owner_only_containment_options": [
                "preserve only redacted incident-class evidence, revoke or rotate the credential outside the repository, then inspect service audit state as the owner"
            ],
            "rollback_or_repair_limits": [
                "rotation does not undo use that already happened",
                "deleting a log or artifact does not prove every copy of the exposed credential is gone",
                "credential containment neither validates nor invalidates any release bytes already published",
            ],
            "residual_consequence_if_contained": "unobserved use before rotation can remain unknown",
            "evidence_to_capture_before_any_action": [
                "the incident class, location class and time, never the credential value",
                "whether execution had started and which target branch it was on",
            ],
        },
        {
            "id": "hf_credential_material_exposed",
            "target": "huggingface_dataset",
            "execution_stage": "credential-shaped material appears before, during or after Hugging Face execution",
            "detection_design": [
                "a command output, log, artifact, repository diff or process listing contains credential-shaped material",
                "the marked-noncredential boundary or secret scan fails",
            ],
            "remote_effect": "the credential may be usable by anyone who observed it; no safe publication state can be inferred",
            "immediate_consequence": "stop execution and do not copy the exposing output",
            "owner_only_containment_options": [
                "preserve only redacted incident-class evidence, revoke or rotate the credential outside the repository, remove any owner-controlled CLI token file, then inspect service audit state as the owner"
            ],
            "rollback_or_repair_limits": [
                "rotation does not undo use that already happened",
                "deleting a log, artifact or token file does not prove every copy of the exposed credential is gone",
                "credential containment neither validates nor invalidates any dataset bytes already published",
            ],
            "residual_consequence_if_contained": "unobserved use before rotation can remain unknown",
            "evidence_to_capture_before_any_action": [
                "the incident class, location class and time, never the credential value",
                "whether execution had started and which planned HF step was reached",
            ],
        },
        {
            "id": "hf_visibility_metadata_or_content_mismatch",
            "target": "huggingface_dataset",
            "execution_stage": "upload completed but public metadata, file set, tags or bytes mismatch the plan",
            "detection_design": [
                "the round-trip checksum command fails",
                "the remote file set, tag targets or public visibility differ from the committed plan",
            ],
            "remote_effect": "incorrect or misleading dataset publication state is public",
            "immediate_consequence": "the upload is not evidence for the committed HF index",
            "owner_only_containment_options": [
                "capture the mismatch first; the owner may correct metadata, upload a corrective commit, retag, or remove owner-controlled material"
            ],
            "rollback_or_repair_limits": [
                "the hub's revision history and external caches are outside this package's control",
                "correction is a new state and does not retroactively validate the bad state",
            ],
            "residual_consequence_if_contained": "wrong bytes or metadata may persist in prior revisions or copies",
            "evidence_to_capture_before_any_action": [
                "the exact digest/listing/tag/visibility mismatch and the committed comparison input",
            ],
        },
    ]
    return {
        "matrix_is_design_not_execution_or_authorization": True,
        "no_rollback_is_authorized_by_this_package": True,
        "every_containment_or_rollback_action_is_owner_only": True,
        "capture_evidence_before_any_remote_mutation": True,
        "public_bytes_may_be_irreversibly_copied_or_cached": True,
        "cross_target_independence": (
            "a GitHub containment action neither repairs nor authorizes an HF containment action, "
            "and vice versa"
        ),
        "service_semantics_are_authoritative_not_preproved": True,
        "plain_boundary": "design, not authorization or execution",
        "rows": rows,
    }


def post_publication_verification_design(
    assets: list[dict[str, Any]], hf_plan: dict[str, Any]
) -> dict[str, Any]:
    """Exact post-publication verification design for GitHub/HF only."""
    return {
        "design_not_executed": True,
        "activation": (
            "only after owner execution for that target reports completion; success in one "
            "target never activates verification as evidence for the other"
        ),
        "acceptance_rule": (
            "exact equality against the committed bindings; any missing, extra, mismatched, "
            "unreachable or unparsable observation fails verification"
        ),
        "independent_target_verification": True,
        "github_release": {
            "verification_node": "github_post_verify",
            "requires_owner_tag_substitution": True,
            "read_credential_policy": {
                "public_unauthenticated_read_first": True,
                "write_credential_required_for_verification": False,
                "write_credential_must_not_be_used_for_verification": True,
            },
            "planned_asset_count": len(assets),
            "checks": [
                {
                    "id": "release_identity",
                    "observation": "the public GitHub release for the owner-chosen tag",
                    "acceptance": (
                        "repository is caiotheodoro/malha, tag is exactly the owner choice, "
                        "and target commit is the indexed release source commit"
                    ),
                    "failure_meaning": "the bytes may be correct but are attributed to the wrong publication identity",
                },
                {
                    "id": "asset_set_exactness",
                    "observation": "the release asset listing",
                    "acceptance": (
                        "the asset names are exactly the committed GitHub SHA256SUMS binding, "
                        "with no missing or extra asset"
                    ),
                    "failure_meaning": "the publication is incomplete or carries unintended material",
                },
                {
                    "id": "asset_byte_exactness",
                    "observation": "a fresh download of every asset into an empty directory",
                    "acceptance": "sha256sum -c SHA256SUMS completes with zero failures",
                    "failure_meaning": "remote bytes are not the committed bytes",
                },
                {
                    "id": "release_manifest_consistency",
                    "observation": "the downloaded RELEASE.json and checksum listing",
                    "acceptance": (
                        "their digests equal the committed checksum binding and the manifest "
                        "crosschecks still hold"
                    ),
                    "failure_meaning": "the release metadata is not the indexed metadata",
                },
            ],
            "negative_controls": [
                "a lookup of a deliberately nonexistent tag must fail rather than verify",
                "flipping one byte in a downloaded copy must make sha256sum -c fail",
                "removing one asset from the download directory must make exact-set verification fail",
            ],
            "evidence_record_fields": [
                "owner-chosen tag",
                "observed release identity and target commit",
                "asset names and byte counts",
                "sha256sum command output status",
                "comparison input hashes, never credential material",
            ],
            "does_not_prove": [
                "that the release source commit was scientifically validated by this verification alone",
                "that no one copied or altered bytes elsewhere",
                "that the git tag can be removed or that removal is desirable",
            ],
        },
        "huggingface_dataset": {
            "verification_node": "hf_post_verify",
            "read_credential_policy": {
                "public_unauthenticated_read_first": True,
                "write_credential_required_for_verification": False,
                "write_credential_must_not_be_used_for_verification": True,
            },
            "planned_file_count": hf_plan["local"]["n_files"],
            "planned_bytes": hf_plan["local"]["bytes"],
            "planned_step_count": len(hf_plan["steps"]),
            "checks": [
                {
                    "id": "receipt_integrity",
                    "observation": "release/hf-v2.2/UPLOAD_RECEIPT.json written by the owner run",
                    "acceptance": (
                        "uploaded=true, state_after=complete, round_trip_checked=true, and the "
                        "receipt names the committed manifest and SHA256SUMS digests"
                    ),
                    "failure_meaning": "the owner run did not complete as publication evidence",
                },
                {
                    "id": "tag_topology",
                    "observation": "public HF tag metadata after execution",
                    "acceptance": (
                        "the v2.1 tag resolves at the pre-upload revision named by the committed "
                        "plan and v2.2-exploratory resolves at the uploaded head"
                    ),
                    "failure_meaning": "the old-head preservation or release-head citation is wrong",
                },
                {
                    "id": "round_trip_byte_exactness",
                    "observation": "a fresh download at revision v2.2-exploratory with the plan's include patterns",
                    "acceptance": (
                        "the downloaded SHA256SUMS is byte-identical and sha256sum -c --quiet "
                        "inside that download completes with zero failures"
                    ),
                    "failure_meaning": "served bytes are not the committed release bytes",
                },
                {
                    "id": "file_set_and_persistence_boundary",
                    "observation": "the public file listing at main and at the release tag",
                    "acceptance": (
                        "the v2.2 include scope matches the planned file set exactly, README.md "
                        "is the v2.2 card, and pre-existing v2.1 payload paths remain untouched"
                    ),
                    "failure_meaning": "the upload either omitted intended files or disturbed paths outside its stated effect",
                },
                {
                    "id": "viewer_and_public_access",
                    "observation": "the public dataset page and viewer without write credentials",
                    "acceptance": "the public page and viewer load the release-visible configs without a write token",
                    "failure_meaning": "byte equality alone did not produce a publicly inspectable dataset",
                },
            ],
            "negative_controls": [
                "dropping one downloaded file must fail exact file-set verification",
                "corrupting one downloaded byte must fail sha256sum verification",
                "reading main instead of the release tag must not be accepted as tag verification",
            ],
            "evidence_record_fields": [
                "observed head and tag revisions",
                "file counts in the planned include scope",
                "round-trip checksum status",
                "viewer/public-access observation class",
                "comparison input hashes, never credential material",
            ],
            "does_not_prove": [
                "that private service-side revision history was erased or can be erased",
                "that external copies or caches do not exist",
                "that the collection page or other repositories were updated; they are outside scope",
            ],
        },
    }


def build() -> dict[str, Any]:
    gh_rel = github_release()
    gh_sums_raw = read_bytes(f"{GH_INDEX}/SHA256SUMS")
    gh_sums = parse_sha256sums(gh_sums_raw)
    assets = github_assets(gh_rel, gh_sums)
    hf_manifest = read_json(f"{HF_INDEX}/MANIFEST.json")
    hf_plan = read_json(f"{HF_INDEX}/UPLOAD_PLAN.json")
    hf_remote = read_json(f"{HF_INDEX}/REMOTE_STATE.json")
    offline = read_json(HF_OFFLINE)
    cross = read_json(HF_CROSS_GZIP)
    cascade = read_json(HF_CASCADE)
    viewer = read_json(HF_VIEWER)
    source_commit = gh_rel["source"]["commit"]
    hf_root_rows = [
        {
            "path": name,
            "sha256": sha256(read_bytes(f"{HF_INDEX}/{name}")),
            "bytes": (ROOT / HF_INDEX / name).stat().st_size,
            "checksum_provenance": f"committed {HF_INDEX}/{name}",
        }
        for name in ("README.md", "VERSIONS.json", "MANIFEST.json", "SHA256SUMS")
    ]
    gh_operator_argv = github_command(OWNER_TAG_PLACEHOLDER, assets)
    roi = integrated_release_order(hf_plan, gh_operator_argv)
    dry = offline["package"]["dry_run_replay"]
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
        "finalized_by_decision": FINALIZED_DECISION,
        "strengthened_by_decision": STRENGTHENED_DECISION,
        "generated_by": SCRIPT,
        "generated_artifact": True,
        "inputs_sha256": input_hashes(),
        "input_pinning": {
            "byte_pinned": list(PINNED_INPUTS),
            "semantic_not_byte_pinned": list(SEMANTIC_INPUTS),
            "why": (
                "the release indexes are the object of this snapshot; closure-phase evidence is "
                "validated semantically without carrying its bytes forward into a source-path artifact; "
                "byte-pinning those followers would recreate the fixed-point defect"
            ),
        },
        "scope": {
            "targets": [
                {
                    "kind": "github_release",
                    "repository": GH_REPO,
                    "label": gh_rel["label"],
                    "owner_action_required": True,
                },
                {
                    "kind": "huggingface_dataset",
                    "repository": HF_REPO,
                    "repo_type": "dataset",
                    "owner_action_required": True,
                },
            ],
            "excluded_targets": [
                "arXiv",
                "Zenodo",
                "pull requests",
                "branch or tag mutation of the source repository",
                "any target not named in targets",
            ],
            "github_and_huggingface_only": True,
            "no_arxiv_submission": True,
        },
        "publication_state": {
            "upload_performed": False,
            "github_release_created": False,
            "huggingface_uploaded": hf_plan["uploaded"],
            "owner_decision_made": False,
            "credential_embedded": False,
            "credential_value_read": False,
            "package_is_authorization": False,
            "input_hashes_current_when_written": True,
            "fixed_point_safe_check_is_integrity_not_freshness": True,
        },
        "source_provenance": {
            "release_source_commit": source_commit,
            "release_source_tree": gh_rel["source"]["tree"],
            "commit_time_epoch": gh_rel["source"]["commit_time"],
            "hf_manifest_names_same_commit": hf_manifest["source"]["commit"] == source_commit,
            "hf_plan_names_same_commit": hf_plan["source_commit"] == source_commit,
            "generation_head_descends_from_source_commit": git_ancestor(source_commit),
            "source_commit_is_the_release_input_not_necessarily_the_package_commit": True,
            "finding_10_clarification": (
                "the release/HF artifacts intentionally name an ancestor source commit; "
                "this package does not redescribe that as an exact-final-head upload plan"
            ),
        },
        "checksum_binding": {
            "algorithm": "sha256",
            "github_release": {
                "index_release_json_sha256": sha256(read_bytes(f"{GH_INDEX}/RELEASE.json")),
                "index_sha256sums_sha256": sha256(gh_sums_raw),
                "files_listing_sha256": gh_rel["files_listing"]["sha256"],
                "assets": assets,
                "asset_count": len(assets),
                "asset_aggregate_sha256": aggregate_digest(
                    [{"path": r["path"], "sha256": r["sha256"]} for r in assets]
                ),
                "manifest_crosscheck": {
                    "bundles_match_sha256sums": all(
                        b["sha256"] == gh_sums.get(b["archive"]) for b in gh_rel["bundles"]
                    ),
                    "snapshot_matches_sha256sums": gh_rel["snapshot"]["sha256"]
                    == gh_sums.get(gh_rel["snapshot"]["archive"]),
                    "release_json_matches_sha256sums": sha256(read_bytes(f"{GH_INDEX}/RELEASE.json"))
                    == gh_sums.get("RELEASE.json"),
                },
            },
            "huggingface_dataset": {
                "manifest_sha256": sha256(read_bytes(f"{HF_INDEX}/MANIFEST.json")),
                "sha256sums_sha256": sha256(read_bytes(f"{HF_INDEX}/SHA256SUMS")),
                "plan_manifest_sha256": hf_plan["manifest_sha256"],
                "plan_sha256sums_sha256": hf_plan["sha256sums_sha256"],
                "commit_invariant_sha256": hf_manifest["commit_invariant_sha256"],
                "root_files": hf_root_rows,
                "root_file_aggregate_sha256": aggregate_digest(
                    [{"path": r["path"], "sha256": r["sha256"]} for r in hf_root_rows]
                ),
                "planned_file_count": hf_plan["local"]["n_files"],
                "planned_bytes": hf_plan["local"]["bytes"],
                "remote_observation_binding": {
                    "exists": hf_remote["exists"],
                    "private": hf_remote["private"],
                    "sha": hf_remote["sha"],
                    "observed_at": hf_remote["observed_at"],
                    "n_files": hf_remote["n_files"],
                    "listing_check": hf_remote["listing_check"],
                    "tags": hf_remote["tags"],
                    "is_a_committed_observation_not_a_live_read": True,
                },
            },
        },
        "offline_and_dry_run_evidence": {
            "huggingface": {
                "offline_proof_receipt": HF_OFFLINE,
                "offline_proof_uploaded_field": offline["uploaded"],
                "audit": {
                    "ok": offline["package"]["audit"]["ok"],
                    "n_checks": offline["package"]["audit"]["n_checks"],
                    "n_failed": offline["package"]["audit"]["n_failed"],
                    "compared_with_git": offline["package"]["audit"]["compared_with_git"],
                },
                "rebuild_elsewhere": {
                    "verdict": offline["package"]["rebuild_elsewhere"]["verdict"],
                    "n_compared": offline["package"]["rebuild_elsewhere"]["n_compared"],
                    "commit_invariant_equal": offline["package"]["rebuild_elsewhere"][
                        "commit_invariant_equal"
                    ],
                },
                "against_committed_index": offline["package"]["against_the_committed_index"],
                "dry_run_replay": {
                    "hub_changed": dry["hub_changed"],
                    "marked_token_in_output_or_files": dry["marked_token_in_output_or_files"],
                    "token_in_syntax_env": dry["token_in_syntax_env"],
                    "requests": dry["requests"],
                    "steps_equal_the_committed_plan": dry["steps_equal_the_committed_plan"],
                    "listing_equals_the_committed_observation": dry[
                        "listing_equals_the_committed_observation"
                    ],
                    "syntax_calls": dry["syntax_calls"],
                },
                "attack_summary": offline["attacks"]["summary"],
                "cross_gzip_summary": cross["summary"],
                "builder_cascade": {
                    "fixed_point": cascade["fixed_point"],
                    "manual_hash_edits": cascade["manual_hash_edits"],
                    "uploaded": cascade["uploaded"],
                },
                "viewer_loadability": {
                    "controls_hold": viewer["verdict"]["controls_hold"],
                    "runs_completed": viewer["verdict"]["runs_completed"],
                    "every_measured_version_loads_every_config": viewer["verdict"][
                        "every_measured_version_loads_every_config"
                    ],
                },
            },
            "github": {
                "cli_probe": github_cli_probe(assets),
                "offline_checksum_binding_only_before_owner_execution": True,
                "no_github_upload_or_release_dry_run_against_github": True,
            },
        },
        "upload_plan_finalization": upload_plan_finalization(hf_plan),
        "proof_matrix": proof_matrix(),
        "release_order_integration": roi,
        "owner_execution_dependency_proof": owner_execution_dependency_proof(roi),
        "scoped_credential_handling_plan": scoped_credential_handling_plan(),
        "rollback_consequence_matrix": rollback_consequence_matrix(),
        "post_publication_verification_design": post_publication_verification_design(
            assets, hf_plan
        ),
        "credential_contract": {
            "common": {
                "credentials_are_operator_supplied_outside_the_repository": True,
                "never_write_a_token_to_the_repository": True,
                "never_place_a_token_on_a_command_line": True,
                "package_contains_marked_noncredential_only": True,
                "credential_scope_can_be_verified_only_by_the_service_at_execution": True,
            },
            "github_release": {
                "required_capability": (
                    "create one release and upload its assets in caiotheodoro/malha"
                ),
                "accepted_environment_variables": ["GH_TOKEN", "GITHUB_TOKEN"],
                "recommended_token_shape": (
                    "a credential limited to contents/release write on caiotheodoro/malha"
                ),
                "owner_must_first_choose": [
                    "the release tag, replacing <OWNER-CHOSEN-TAG>",
                    "whether to proceed at all",
                    "that the release source commit is the intended commit",
                ],
                "working_directory": (
                    "the built release directory holding README.md, RELEASE.json, SHA256SUMS, "
                    "bundles/ and snapshot/; not the repository root"
                ),
                "materialize_commands": [
                    "uv run python scripts/build_release.py build --ref "
                    + source_commit
                    + " --out dist/release",
                    "uv run python scripts/build_release.py verify --dir dist/release --index "
                    + GH_INDEX,
                ],
                "operator_command_argv_template": gh_operator_argv,
                "operator_command_shell_template": shlex.join(gh_operator_argv),
                "post_execution_verification": [
                    "download every release asset into an empty directory",
                    "run sha256sum -c SHA256SUMS there",
                    "compare RELEASE.json and the asset list with this package's checksum binding",
                ],
            },
            "huggingface_dataset": {
                "required_capability": (
                    "write caiotheodoro/malha-benchmark, preferably as a fine-grained token "
                    "limited to that dataset repository"
                ),
                "accepted_sources_without_reading_values": [
                    "HF_TOKEN",
                    "HUGGING_FACE_HUB_TOKEN",
                    "the Hugging Face CLI token file",
                ],
                "owner_runbook": "docs/HF_UPLOAD_RUNBOOK.md",
                "planned_steps": hf_steps(hf_plan),
                "one_command_after_owner_decision": "make hf-publish",
                "refusal_without_credential_exit": 3,
            },
        },
        "owner_authorization_path": {
            "decision_record_written": False,
            "template_not_a_decision": {
                "github_release_tag": None,
                "publish_github_release": None,
                "publish_huggingface_dataset": None,
                "operator_identity": None,
                "credential_scope_attested_by_operator": None,
            },
            "nulls_mean_not_decided": True,
            "required_before_any_execution": [
                "the owner chooses whether each target is published at all",
                "the owner chooses the GitHub release tag",
                "the owner attests the credential scope outside this repository",
                "the release-order and readiness preflight commands pass at the intended head",
            ],
        },
        "operator_sequence": {
            "does_not_execute_any_step": True,
            "common_preflight_commands": [
                "make release-order",
                "make release-closure-check",
                "make hf-readiness",
                "make hf-readiness-attacks",
                "make hf-offline-proof-check",
                "make hf-cross-gzip-check",
                "make hf-upload-gate",
            ],
            "github_release_commands_are_templates_until_owner_tag_choice": True,
            "huggingface_commands_are_the_committed_plan": True,
            "operator_freshness_command": (
                "uv run python scripts/publication_evidence_package.py check --current"
            ),
            "stop_conditions": [
                "any release-order, readiness, checksum, attack or proof check fails",
                "the live remote differs from the committed observation",
                "the owner has not chosen the GitHub tag or whether to proceed",
                "a credential is absent, overbroad, in a command line, or would be written to the repository",
                "any output or artifact contains credential-shaped material",
            ],
        },
        "limits": [
            "No release or upload has been performed; the public HF dataset remains as separately observed.",
            "The GitHub loopback probe does not show that GitHub accepts the command, the tag or the token scope.",
            "The HF CLI syntax check and dry-run replay do not show that the hub accepts the upload.",
            "Checksum bindings prove what the committed release index names, not that a remote copy is intact until post-publication download verification.",
            "The two residual HF attack rows remain not caught by the offline proof and require human inspection.",
            "This source-path snapshot is not a D107 closure layer: at a future release head it must be reread as release evidence, not treated as proof that the close fixed point is current.",
            "This package does not close the release ordering, make an owner decision, or replace make release-order.",
        ],
    }
    return report


def render(report: dict[str, Any]) -> str:
    sp = report["source_provenance"]
    gh = report["checksum_binding"]["github_release"]
    hf = report["checksum_binding"]["huggingface_dataset"]
    state = report["publication_state"]
    hf_ev = report["offline_and_dry_run_evidence"]["huggingface"]
    gh_ev = report["offline_and_dry_run_evidence"]["github"]["cli_probe"]
    fin = report["upload_plan_finalization"]
    roi = report["release_order_integration"]
    depproof = report["owner_execution_dependency_proof"]
    credplan = report["scoped_credential_handling_plan"]
    rollback = report["rollback_consequence_matrix"]
    verify_design = report["post_publication_verification_design"]
    dag = roi["execution_dag"]
    lines = [
        "# GitHub/Hugging Face publication evidence package",
        "",
        f"Generated by `{SCRIPT}` from committed artifacts; do not edit by hand.",
        f"Schema `{SCHEMA}`, decision `{DECISION}`, finalized by `{FINALIZED_DECISION}`, strengthened by `{STRENGTHENED_DECISION}`.",
        "",
        "**This package decides and publishes nothing.** It is evidence binding for",
        "GitHub Releases and the named Hugging Face dataset only. It is not an arXiv",
        "package, not an owner decision, not a credential store and not authorization.",
        "",
        "## Scope and state",
        "",
        "| field | value |",
        "|---|---|",
        f"| targets | GitHub `{GH_REPO}` release `{report['scope']['targets'][0]['label']}`; HF dataset `{HF_REPO}` |",
        f"| excluded targets | {', '.join(report['scope']['excluded_targets'])} |",
        f"| upload performed | `{state['upload_performed']}` |",
        f"| GitHub release created | `{state['github_release_created']}` |",
        f"| Hugging Face uploaded | `{state['huggingface_uploaded']}` |",
        f"| owner decision made | `{state['owner_decision_made']}` |",
        f"| credential embedded or read | `{state['credential_embedded']}` / `{state['credential_value_read']}` |",
        "",
        "## Provenance",
        "",
        "| field | value |",
        "|---|---|",
        f"| release source commit | `{sp['release_source_commit']}` |",
        f"| release source tree | `{sp['release_source_tree']}` |",
        f"| HF manifest names same commit | `{sp['hf_manifest_names_same_commit']}` |",
        f"| HF plan names same commit | `{sp['hf_plan_names_same_commit']}` |",
        f"| generation HEAD descends from source | `{sp['generation_head_descends_from_source_commit']}` |",
        "",
        sp["finding_10_clarification"] + ".",
        "",
        "## Checksum binding",
        "",
        "| surface | binding |",
        "|---|---|",
        f"| GitHub assets | `{gh['asset_count']}` assets; aggregate `{gh['asset_aggregate_sha256']}` |",
        f"| GitHub RELEASE.json | `{gh['index_release_json_sha256']}` |",
        f"| GitHub SHA256SUMS | `{gh['index_sha256sums_sha256']}` |",
        f"| HF manifest | `{hf['manifest_sha256']}` |",
        f"| HF SHA256SUMS | `{hf['sha256sums_sha256']}` |",
        f"| HF commit-invariant digest | `{hf['commit_invariant_sha256']}` |",
        f"| HF root index files aggregate | `{hf['root_file_aggregate_sha256']}` |",
        "",
        "The GitHub asset rows in the JSON bind every archive, snapshot, checksum",
        "listing and manifest to the committed `SHA256SUMS`; `SHA256SUMS` itself is",
        "bound by hashing the committed index copy because a checksum file cannot",
        "carry its own digest inside itself.",
        "",
        "## Dry-run and offline evidence",
        "",
        "### Hugging Face",
        "",
        "| evidence | result |",
        "|---|---|",
        f"| independent audit | ok `{hf_ev['audit']['ok']}`, failed checks `{hf_ev['audit']['n_failed']}` |",
        f"| second-clone rebuild | `{hf_ev['rebuild_elsewhere']['verdict']}`, files compared `{hf_ev['rebuild_elsewhere']['n_compared']}` |",
        f"| committed-index comparison | `{hf_ev['against_committed_index']['verdict']}` |",
        f"| dry run changed hub | `{hf_ev['dry_run_replay']['hub_changed']}` |",
        f"| marked token in output/files | `{hf_ev['dry_run_replay']['marked_token_in_output_or_files']}` |",
        f"| dry-run requests with authorization/body | `{hf_ev['dry_run_replay']['requests']['with_authorization']}` / `{hf_ev['dry_run_replay']['requests']['with_body']}` |",
        f"| attack rows holding | `{hf_ev['attack_summary']['n_rows_that_hold']}` of `{hf_ev['attack_summary']['n_rows']}` |",
        f"| residual not-caught rows | `{len(hf_ev['attack_summary']['not_caught'])}` |",
        f"| builder cascade fixed point / manual hash edits | `{hf_ev['builder_cascade']['fixed_point']}` / `{hf_ev['builder_cascade']['manual_hash_edits']}` |",
        "",
        "### GitHub release",
        "",
        "| evidence | result |",
        "|---|---|",
        f"| CLI probe measured | `{gh_ev.get('measured')}` |",
        f"| endpoint | `{gh_ev.get('endpoint')}` |",
        f"| external network | `{gh_ev.get('external_network')}` |",
        f"| arguments accepted before release lookup | `{gh_ev.get('arguments_accepted_before_release_lookup')}` |",
        f"| connection refused at loopback | `{gh_ev.get('connection_refused_at_loopback')}` |",
        f"| release created or asset uploaded | `{gh_ev.get('release_created')}` / `{gh_ev.get('asset_uploaded')}` |",
        f"| marked token in output | `{gh_ev.get('marked_token_in_output')}` |",
        "",
        "The probe's tag is a non-release rehearsal tag. It uses zero-length",
        "placeholders at the exact asset paths, a marked non-credential and",
        "`GH_HOST=127.0.0.1:9`. It proves argument acceptance and containment to",
        "loopback only; it proves nothing about GitHub acceptance or token scope.",
        "",
        "## Finalized not-started state",
        "",
        "| field | value |",
        "|---|---|",
        f"| state label | `{fin['state_label']}` |",
        f"| HF mode / remote state / uploaded | `{fin['huggingface']['mode']}` / `{fin['huggingface']['remote_state']}` / `{fin['huggingface']['uploaded']}` |",
        f"| HF credential present when planned | `{fin['huggingface']['credentials_present_when_planned']}` |",
        f"| credential-absence scope | {fin['credential_absence_scope']} |",
        f"| HF blockers | `{fin['huggingface']['blocker_count']}` |",
        f"| GitHub state | `{fin['github']['state']}` |",
        f"| GitHub release created / asset uploaded / tag chosen | `{fin['github']['release_created']}` / `{fin['github']['asset_uploaded']}` / `{fin['github']['tag_chosen']}` |",
        "",
        "`not_started` is the correct pre-execution state of a release whose bytes are",
        "absent from the remote. It is not a failed upload, and credential absence is a",
        "stop condition rather than a defect. Finalized here means the evidence packing",
        "is finished for this dry-run state; it does not mean the owner decided, the",
        "head is closed, a credential has the needed scope, or either service accepts",
        "the commands.",
        "",
        "## Proof matrix",
        "",
        "| evidence | artifact | supports | does not support |",
        "|---|---|---|---|",
        *[
            "| `{}` | `{}` | {} | {} |".format(
                row["id"],
                row["artifact"],
                "; ".join(row["supports"]),
                "; ".join(row["does_not_support"]),
            )
            for row in report["proof_matrix"]
        ],
        "",
        "## Release-order execution integration",
        "",
        "| field | value |",
        "|---|---|",
        f"| release-order authority | `{roi['authority']['verdict_command']}` then `{roi['authority']['closure_check_command']}` |",
        f"| verdict copied into this package | `{not roi['authority']['verdict_is_not_copied_into_this_package']}` |",
        "| package paths classified as | `{}` |".format(
            ", ".join(
                f"{path}: {layer}"
                for path, layer in sorted(roi["package_position"]["paths"].items())
            )
        ),
        f"| package is a closure layer | `{not roi['package_position']['is_not_a_closure_layer']}` |",
        f"| target branches independent after common gates | `{dag['independent_target_branches_after_common_gates']}` |",
        f"| GitHub/HF execution order edge | `{not dag['no_github_huggingface_order_edge']}` |",
        "",
        "The D107 layer order carried in the JSON is "
        + " → ".join(f"`{x['layer']}`" for x in roi["d107_layer_order"])
        + ". This package is downstream evidence, not a layer: copying the moving",
        "release-order verdict into it would freeze a fact about HEAD that the commit",
        "cannot contain. The authoritative verdict remains the command output at the",
        "intended head.",
        "",
        "| node | depends on | writes remote | kind |",
        "|---|---|---|---|",
        *[
            f"| `{node['id']}` | `{', '.join(node['depends_on']) or '—'}` | `{node['writes_remote']}` | `{node['kind']}` |"
            for node in dag["nodes"]
        ],
        "",
        "The execution graph is a partial order, not a publication decision and not a",
        "target choice. The GitHub and HF branches share owner, closure and freshness",
        "gates, but neither branch depends on the other branch's remote execution.",
        "Every execution node remains unexecuted here.",
        "",
        "## Owner execution dependency proof",
        "",
        "| target | execution | required gates in dependency closure | post-verification downstream |",
        "|---|---|---|---|",
        *[
            "| `{}` | `{}` | `{}` / `{}` | `{}` |".format(
                row["target"],
                row["execution_node"],
                row["required_gates_are_proven_preconditions"],
                len(row["missing_required_gate_ancestors"]),
                row["verification_is_downstream_of_execution"],
            )
            for row in depproof["target_proofs"]
        ],
        "",
        "The proof is a dependency-closure proof over the package DAG: `depends_on` is",
        "conjunctive, every remote-writing execution node has the common owner/closure/",
        "freshness gates in its transitive prerequisites, and each target has its own",
        "branch gate. Because owner authorization is unsatisfied and is not a decision",
        "record, this package supplies no lawful transition into remote execution. The",
        "proof says nothing about service acceptance, live credential scope, or a closed",
        "future head.",
        "",
        "## Scoped credential handling plan",
        "",
        "| target | permitted sources | minimum-scope boundary |",
        "|---|---|---|",
        "| GitHub release | `{}` | {} |".format(
            ", ".join(credplan["github_release"]["permitted_sources"]),
            credplan["github_release"]["minimum_scoped_capability"],
        ),
        "| Hugging Face dataset | `{}` | {} |".format(
            ", ".join(credplan["huggingface_dataset"]["permitted_sources"]),
            credplan["huggingface_dataset"]["minimum_scoped_capability"],
        ),
        "",
        "Credentials are environment or service-CLI inputs supplied by the owner outside",
        "the repository. They are never command-line arguments, repository content, log",
        "content or agent process-wide ambient state. The JSON carries prohibited source",
        "classes, forbidden broad-scope examples, per-target child-environment rules and",
        "the redaction/rotation stop rule. This section is a handling design, not a",
        "credential and not the owner's scope attestation. Credential-absence evidence",
        "is bounded to the committed HF plan, the marked loopback probes and the secret-shape",
        "scan of this package; it is not a live scan of the operator machine or owner",
        "environment.",
        "",
        "## Rollback and consequence matrix",
        "",
        "| row | stage | immediate consequence | residual after containment |",
        "|---|---|---|---|",
        *[
            "| `{}` | {} | {} | {} |".format(
                row["id"],
                row["execution_stage"],
                row["immediate_consequence"],
                row["residual_consequence_if_contained"],
            )
            for row in rollback["rows"]
        ],
        "",
        "The matrix is design, not execution or authorization. Every containment or",
        "rollback action is owner-only, evidence is captured before any remote mutation,",
        "and public bytes may already have been copied or cached. A correction is a new",
        "remote state; it never proves the mistaken state did not exist.",
        "",
        "## Post-publication verification design",
        "",
        "| target | activation | exact checks | negative controls |",
        "|---|---|---|---|",
        "| GitHub release | after owner GitHub execution only | `{}` | `{}` |".format(
            len(verify_design["github_release"]["checks"]),
            len(verify_design["github_release"]["negative_controls"]),
        ),
        "| Hugging Face dataset | after owner HF execution only | `{}` | `{}` |".format(
            len(verify_design["huggingface_dataset"]["checks"]),
            len(verify_design["huggingface_dataset"]["negative_controls"]),
        ),
        "",
        "Verification activates only after the owner execution for that target and uses",
        "exact equality: identity, asset or file-set completeness, byte digests, tag",
        "topology, receipt consistency and public inspectability as applicable. Missing,",
        "extra, corrupt, unreachable or unparsable evidence fails. The JSON names negative",
        "controls and what even a passed verification does not prove.",
        "",
        "## Credential-bound operator boundary",
        "",
        "No credential is in this package. Before any execution the owner must choose",
        "whether to proceed and must choose the GitHub tag replacing",
        "`<OWNER-CHOSEN-TAG>`. GitHub credentials may come only from `GH_TOKEN` or",
        "`GITHUB_TOKEN` in the child environment; Hugging Face credentials only from",
        "`HF_TOKEN`, `HUGGING_FACE_HUB_TOKEN` or the CLI token file. A token is never",
        "written to the repository, placed on a command line or printed.",
        "",
        "The JSON carries an all-null owner authorization template. Null means not",
        "decided; it is a shape for the owner's path, not a decision record. The",
        "GitHub command runs in the materialized release directory, not the repository",
        "root; the JSON carries the exact build/verify commands that materialize it.",
        "The receipt-tier check is fixed-point-safe integrity validation, not a",
        "freshness proof; the JSON names the `--current` operator preflight command.",
        "",
        "Common preflight commands are listed in the JSON and remain checks to run,",
        "not steps this package ran. The HF execution commands are the committed",
        "upload plan; the GitHub command remains a template until the owner's tag",
        "choice. If any check fails, the live remote moved, a credential is absent or",
        "overbroad, or credential-shaped material appears, stop.",
        "",
        "## Limits",
        "",
        *[f"- {x}" for x in report["limits"]],
        "",
    ]
    return "\n".join(lines)


def scan_secrets(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [hit for v in value.values() for hit in scan_secrets(v)]
    if isinstance(value, list):
        return [hit for v in value for hit in scan_secrets(v)]
    if isinstance(value, str):
        return SECRET_SHAPE.findall(value)
    return []


def validate_report(rep: dict[str, Any], *, current: bool = False) -> list[str]:
    """Validate the package.

    With ``current=False`` this is the fixed-point-safe integrity check: it does not
    compare the snapshot with moving release/closure files. With ``current=True`` it
    also proves that the snapshot is the present committed state; that mode is for
    generation and operator preflight, not for the receipt tier.
    """
    errors: list[str] = []
    if rep.get("schema") != SCHEMA:
        errors.append("schema mismatch")
    if rep.get("decision") != DECISION:
        errors.append("decision mismatch")
    if rep.get("finalized_by_decision") != FINALIZED_DECISION:
        errors.append("finalizing decision mismatch")
    if rep.get("strengthened_by_decision") != STRENGTHENED_DECISION:
        errors.append("strengthening decision mismatch")
    state = rep.get("publication_state", {})
    for key in (
        "upload_performed",
        "github_release_created",
        "owner_decision_made",
        "credential_embedded",
        "credential_value_read",
        "package_is_authorization",
    ):
        if state.get(key) is not False:
            errors.append(f"publication_state.{key} is not false")
    if state.get("huggingface_uploaded") is not False:
        errors.append("the package records an HF upload")
    if state.get("input_hashes_current_when_written") is not True:
        errors.append("the package does not record that its input hashes were current when written")
    if state.get("fixed_point_safe_check_is_integrity_not_freshness") is not True:
        errors.append("the integrity/freshness distinction was removed")
    scope = rep.get("scope", {})
    kinds = sorted(t.get("kind") for t in scope.get("targets", []))
    if kinds != ["github_release", "huggingface_dataset"]:
        errors.append(f"targets are not GitHub/HF only: {kinds}")
    if not scope.get("github_and_huggingface_only") or not scope.get("no_arxiv_submission"):
        errors.append("scope does not exclude everything except GitHub/HF")
    if "arXiv" not in scope.get("excluded_targets", []):
        errors.append("arXiv is not an excluded target")
    owner_path = rep.get("owner_authorization_path", {})
    if owner_path.get("decision_record_written") is not False:
        errors.append("owner authorization path claims a written decision")
    template = owner_path.get("template_not_a_decision", {})
    if any(v is not None for v in template.values()):
        errors.append("owner authorization template is no longer all-null/not-decided")
    if owner_path.get("nulls_mean_not_decided") is not True:
        errors.append("owner authorization null semantics were removed")

    fin = rep.get("upload_plan_finalization", {})
    if fin.get("state_label") != "dry_run_not_started_owner_action_required":
        errors.append("upload finalization state label changed")
    for key in (
        "state_is_finalized_as_evidence",
        "not_started_is_not_a_failed_upload",
        "credentials_absent_is_a_stop_condition_not_a_defect",
    ):
        if fin.get(key) is not True:
            errors.append(f"upload finalization {key} is not true")
    if "machine-local" not in fin.get("credential_absence_scope", ""):
        errors.append("credential absence is not scoped to the committed planning observation")
    hf_fin = fin.get("huggingface", {})
    for key, wanted in (
        ("mode", "dry-run"),
        ("remote_state", "not_started"),
        ("uploaded", False),
        ("remote_observed", True),
        ("blocker_count", 0),
        ("credentials_present_when_planned", False),
        ("credential_sources_when_planned", []),
        ("cli_all_arguments_accepted_at_loopback", True),
    ):
        if hf_fin.get(key) != wanted:
            errors.append(f"HF finalization {key} is not {wanted!r}")
    gh_fin = fin.get("github", {})
    if gh_fin.get("state") != "template_not_started_owner_tag_and_decision_required":
        errors.append("GitHub finalization state changed")
    for key in ("release_created", "asset_uploaded", "tag_chosen"):
        if gh_fin.get(key) is not False:
            errors.append(f"GitHub finalization {key} is not false")
    if gh_fin.get("probe_is_loopback_only") is not True:
        errors.append("GitHub finalization lost the loopback-only boundary")
    if not fin.get("finalized_does_not_mean") or not any(
        "owner has decided" in x for x in fin.get("finalized_does_not_mean", [])
    ):
        errors.append("upload finalization no longer says what it does not mean")

    matrix = rep.get("proof_matrix", [])
    if [row.get("id") for row in matrix] != [row["id"] for row in proof_matrix()]:
        errors.append("proof matrix rows are not the finalized rows")
    for row in matrix:
        if not row.get("supports") or not row.get("does_not_support"):
            errors.append(f"proof matrix row {row.get('id')} lost a support boundary")
    proof_text = json.dumps(matrix, sort_keys=True)
    for phrase in ("hub acceptance", "token scope", "a closed head"):
        if phrase not in proof_text:
            errors.append(f"proof matrix no longer keeps {phrase!r} outside the evidence")

    roi = rep.get("release_order_integration", {})
    auth = roi.get("authority", {})
    if auth.get("verdict_command") != "make release-order":
        errors.append("release-order authority command changed")
    if auth.get("closure_check_command") != "make release-closure-check":
        errors.append("release-closure authority command changed")
    if auth.get("verdict_is_not_copied_into_this_package") is not True:
        errors.append("a moving release-order verdict was copied into the package")
    pos = roi.get("package_position", {})
    if pos.get("paths") != {REPORT_REL: "downstream_evidence", DOC_REL: "downstream_evidence"}:
        errors.append("package paths are not classified as downstream evidence")
    if pos.get("in_proof_downstream") is not True or pos.get("is_not_a_closure_layer") is not True:
        errors.append("the package lost its non-closure downstream-evidence position")
    if [x.get("layer") for x in roi.get("d107_layer_order", [])] != list(EXPECTED_D107_LAYERS):
        errors.append("the D107 layer order is not the package's integrated order")

    dag = roi.get("execution_dag", {})
    nodes = dag.get("nodes", [])
    ids = [node.get("id") for node in nodes]
    if len(ids) != len(set(ids)):
        errors.append("execution DAG has duplicate node ids")
    by_id = {node.get("id"): node for node in nodes}
    needed = {
        "owner_authorization",
        "release_order_closed",
        "package_freshness",
        "github_credential_scope_gate",
        "hf_credential_scope_gate",
        "github_materialize_verify",
        "github_execute",
        "github_post_verify",
        "hf_upload_gate",
        "hf_execute",
        "hf_post_verify",
    }
    if set(ids) != needed:
        errors.append("execution DAG nodes are not the finalized GitHub/HF nodes")
    edges = dag_edges(nodes)
    if edges != {tuple(x) for x in dag.get("edges", [])}:
        errors.append("execution DAG edges do not match node dependencies")
    for a, b in edges:
        if a in reachable(edges, b):
            errors.append(f"execution DAG has a cycle through {a}->{b}")
    if "hf_execute" in reachable(edges, "github_execute") or (
        "github_execute" in reachable(edges, "hf_execute")
    ):
        errors.append("execution DAG orders one target's execution behind the other")
    if dag.get("partial_order_not_a_target_choice") is not True:
        errors.append("execution DAG is no longer labelled as not a target choice")
    if dag.get("independent_target_branches_after_common_gates") is not True:
        errors.append("execution DAG lost the independent-branch boundary")
    if dag.get("no_github_huggingface_order_edge") is not True:
        errors.append("execution DAG claims a GitHub/HF target order edge")
    owner_node = by_id.get("owner_authorization", {})
    if owner_node.get("satisfied") is not False or owner_node.get("not_a_decision_record") is not True:
        errors.append("owner authorization DAG node is satisfied or a decision record")
    credential_gate_sources = {
        "github_credential_scope_gate": ["GH_TOKEN", "GITHUB_TOKEN"],
        "hf_credential_scope_gate": [
            "HF_TOKEN",
            "HUGGING_FACE_HUB_TOKEN",
            "the Hugging Face CLI token file",
        ],
    }
    for nid, sources in credential_gate_sources.items():
        node = by_id.get(nid, {})
        if node.get("depends_on") != ["owner_authorization"]:
            errors.append(f"{nid} does not depend exactly on owner authorization")
        if node.get("satisfied") is not False or node.get("not_a_decision_record") is not True:
            errors.append(f"{nid} is satisfied or treated as a decision record")
        if node.get("writes_remote") is not False or node.get("credential_value_read") is not False:
            errors.append(f"{nid} writes remotely or reads a credential value")
        if node.get("service_scope_is_not_preproved") is not True:
            errors.append(f"{nid} pre-proves service credential scope")
        if node.get("credential_sources_allowed") != sources:
            errors.append(f"{nid} credential source allowlist changed")
    if "github_credential_scope_gate" not in by_id.get("github_execute", {}).get("depends_on", []):
        errors.append("GitHub execution does not depend on the scoped-credential gate")
    if "hf_credential_scope_gate" not in by_id.get("hf_execute", {}).get("depends_on", []):
        errors.append("HF execution does not depend on the scoped-credential gate")
    for nid in ("github_execute", "hf_execute"):
        node = by_id.get(nid, {})
        if node.get("writes_remote") is not True or node.get("not_executed_here") is not True:
            errors.append(f"{nid} lost its unexecuted owner-remote boundary")
    if OWNER_TAG_PLACEHOLDER not in by_id.get("github_execute", {}).get(
        "command_argv_template", []
    ):
        errors.append("GitHub execution node does not keep the owner tag placeholder")
    if by_id.get("hf_execute", {}).get("command") != "make hf-publish":
        errors.append("HF execution node is not the gated publish command")
    contract_node_argv = (
        rep.get("credential_contract", {})
        .get("github_release", {})
        .get("operator_command_argv_template", [])
    )
    if by_id.get("github_execute", {}).get("command_argv_template") != contract_node_argv:
        errors.append("GitHub execution node and credential-contract command differ")

    depproof = rep.get("owner_execution_dependency_proof", {})
    if set(ids) == needed:
        try:
            expected_depproof = owner_execution_dependency_proof(roi)
        except (KeyError, TypeError):
            expected_depproof = None
        if expected_depproof is not None and depproof != expected_depproof:
            errors.append("owner execution dependency proof is not the proof of the execution DAG")
    if depproof.get("depends_on_is_conjunctive") is not True:
        errors.append("owner execution dependency proof lost conjunctive dependency semantics")
    if depproof.get("proof_is_about_the_operator_plan_not_service_behavior") is not True:
        errors.append("owner execution dependency proof claims service behavior")
    if depproof.get("all_remote_execution_gated") is not True:
        errors.append("owner execution dependency proof no longer proves both execution branches gated")
    proof_rows = depproof.get("target_proofs", [])
    if sorted(row.get("target") for row in proof_rows) != ["github_release", "huggingface_dataset"]:
        errors.append("owner execution dependency proof does not cover exactly GitHub and HF")
    for row in proof_rows:
        if row.get("missing_required_gate_ancestors") != []:
            errors.append(f"{row.get('target')} dependency proof has a missing required gate")
        if row.get("required_gates_are_proven_preconditions") is not True:
            errors.append(f"{row.get('target')} dependency proof does not prove its required gates")
        if row.get("execution_writes_remote") is not True:
            errors.append(f"{row.get('target')} dependency proof lost the remote-write boundary")
        if row.get("execution_not_executed_here") is not True:
            errors.append(f"{row.get('target')} dependency proof claims execution here")
        if row.get("verification_is_downstream_of_execution") is not True:
            errors.append(f"{row.get('target')} post-verification is not downstream of execution")
        closure = row.get("dependency_closure_topological_order", [])
        position = {nid: i for i, nid in enumerate(closure)}
        if len(position) != len(closure) or any(
            dep in position and position[dep] > position[node["id"]]
            for node in nodes
            if node.get("id") in position
            for dep in node.get("depends_on", [])
        ):
            errors.append(f"{row.get('target')} dependency closure is not prerequisites-first")
    depproof_text = json.dumps(depproof, sort_keys=True)
    for phrase in ("not a decision record", "no lawful transition", "service"):
        if phrase not in depproof_text:
            errors.append(f"owner execution dependency proof lost the boundary phrase {phrase!r}")

    scoped_plan = rep.get("scoped_credential_handling_plan", {})
    if scoped_plan != scoped_credential_handling_plan():
        errors.append("scoped credential handling plan is not the generated plan")
    if scoped_plan.get("plan_is_not_a_credential_or_scope_attestation") is not True:
        errors.append("scoped credential plan is treated as a credential or attestation")
    if scoped_plan.get("credential_values_are_never_read_or_recorded_by_this_package") is not True:
        errors.append("scoped credential plan lost the no-value-read boundary")
    absence_evidence = scoped_plan.get("credential_absence_evidence", {})
    if absence_evidence.get("package_and_rendering_must_pass_credential_shape_scan") is not True:
        errors.append("scoped credential plan lost the package/rendering scan requirement")
    if absence_evidence.get("github_probe_uses_marked_noncredential_at_loopback") is not True:
        errors.append("scoped credential plan lost the loopback marked-noncredential evidence boundary")
    if absence_evidence.get("not_a_live_machine_or_owner_environment_scan") is not True:
        errors.append("scoped credential plan claims a live machine or owner-environment scan")
    scoped_common = scoped_plan.get("common_controls", {})
    prohibited = set(scoped_common.get("prohibited_sources", []))
    for required in (
        "command-line arguments",
        "repository files or generated artifacts",
        "log messages, receipts or provenance records",
    ):
        if required not in prohibited:
            errors.append(f"scoped credential plan permits {required}")
    gh_scope = scoped_plan.get("github_release", {})
    hf_scope = scoped_plan.get("huggingface_dataset", {})
    if gh_scope.get("execution_dag_gate") != "github_credential_scope_gate":
        errors.append("GitHub credential plan is detached from its execution-DAG gate")
    if hf_scope.get("execution_dag_gate") != "hf_credential_scope_gate":
        errors.append("HF credential plan is detached from its execution-DAG gate")
    if gh_scope.get("permitted_sources") != ["GH_TOKEN", "GITHUB_TOKEN"]:
        errors.append("GitHub credential sources are not the scoped environment allowlist")
    if hf_scope.get("permitted_sources") != [
        "HF_TOKEN",
        "HUGGING_FACE_HUB_TOKEN",
        "the Hugging Face CLI token file",
    ]:
        errors.append("HF credential sources are not the scoped allowlist")
    scoped_text = json.dumps(scoped_plan, sort_keys=True)
    for phrase in (
        "caiotheodoro/malha",
        "caiotheodoro/malha-benchmark",
        "never_on_command_line",
        "rotate",
    ):
        if phrase not in scoped_text:
            errors.append(f"scoped credential plan lost {phrase!r}")
    if "--token" in scoped_text:
        errors.append("scoped credential plan contains a token command-line option")

    rollback = rep.get("rollback_consequence_matrix", {})
    if rollback != rollback_consequence_matrix():
        errors.append("rollback/consequence matrix is not the generated matrix")
    for key in (
        "matrix_is_design_not_execution_or_authorization",
        "no_rollback_is_authorized_by_this_package",
        "every_containment_or_rollback_action_is_owner_only",
        "capture_evidence_before_any_remote_mutation",
        "public_bytes_may_be_irreversibly_copied_or_cached",
        "service_semantics_are_authoritative_not_preproved",
    ):
        if rollback.get(key) is not True:
            errors.append(f"rollback matrix {key} is not true")
    rollback_ids = sorted(row.get("id") for row in rollback.get("rows", []))
    if rollback_ids != sorted(
        row["id"] for row in rollback_consequence_matrix()["rows"]
    ):
        errors.append("rollback matrix rows are not the designed GitHub/HF partial-state rows")
    for row in rollback.get("rows", []):
        if row.get("target") not in ("github_release", "huggingface_dataset"):
            errors.append("rollback matrix contains a target outside GitHub/HF")
        if not row.get("evidence_to_capture_before_any_action"):
            errors.append(f"rollback row {row.get('id')} lacks evidence capture")
        if not row.get("rollback_or_repair_limits"):
            errors.append(f"rollback row {row.get('id')} lacks rollback limits")
    rollback_text = json.dumps(rollback, sort_keys=True)
    for phrase in ("copied", "cached", "not authorization", "owner"):
        if phrase not in rollback_text:
            errors.append(f"rollback matrix lost the irreversibility boundary {phrase!r}")

    if current:
        hf_plan_now = read_json(f"{HF_INDEX}/UPLOAD_PLAN.json")
        if fin != upload_plan_finalization(hf_plan_now):
            errors.append("upload plan finalization is not current")
        expected_now = integrated_release_order(
            hf_plan_now, by_id.get("github_execute", {}).get("command_argv_template", [])
        )
        if roi != expected_now:
            errors.append("release-order integration is not current")

    hashes = rep.get("inputs_sha256", {})
    missing_inputs = sorted(set(PINNED_INPUTS) - set(hashes))
    if missing_inputs:
        errors.append(f"input hash entries missing: {missing_inputs}")
    if sorted(set(hashes) - set(PINNED_INPUTS)):
        errors.append("a semantic or unknown input was byte-pinned")
    pinning = rep.get("input_pinning", {})
    if pinning.get("byte_pinned") != list(PINNED_INPUTS):
        errors.append("byte-pinned input classification is wrong")
    if pinning.get("semantic_not_byte_pinned") != list(SEMANTIC_INPUTS):
        errors.append("semantic input classification is wrong")
    if current:
        for rel in PINNED_INPUTS:
            now = sha256(read_bytes(rel)) if (ROOT / rel).is_file() else None
            if hashes.get(rel) != now:
                errors.append(f"input hash moved: {rel}")

    prov = rep.get("source_provenance", {})
    source = prov.get("release_source_commit")
    if prov.get("hf_manifest_names_same_commit") is not True:
        errors.append("HF manifest commit binding is not true")
    if prov.get("hf_plan_names_same_commit") is not True:
        errors.append("HF plan commit binding is not true")
    if prov.get("generation_head_descends_from_source_commit") is not True:
        errors.append("HEAD does not descend from the release source commit")
    if not prov.get("source_commit_is_the_release_input_not_necessarily_the_package_commit"):
        errors.append("the ancestor-source-commit qualification was removed")
    if current:
        gh_rel_now = github_release()
        hf_manifest_now = read_json(f"{HF_INDEX}/MANIFEST.json")
        hf_plan_now = read_json(f"{HF_INDEX}/UPLOAD_PLAN.json")
        now_source = gh_rel_now["source"]["commit"]
        if source != now_source:
            errors.append("report names another GitHub release source commit")
        if hf_manifest_now["source"]["commit"] != now_source or hf_plan_now["source_commit"] != now_source:
            errors.append("current HF index/plan and GitHub release index name different commits")
        if git_ancestor(now_source) is not True:
            errors.append("HEAD does not currently descend from the release source commit")

    got = rep.get("checksum_binding", {}).get("github_release", {})
    assets = got.get("assets", [])
    asset_pairs = [{"path": r.get("path", ""), "sha256": r.get("sha256", "")} for r in assets]
    if got.get("asset_aggregate_sha256") != aggregate_digest(asset_pairs):
        errors.append("GitHub asset aggregate digest is wrong")
    if not all(re.fullmatch(r"[0-9a-f]{64}", r.get("sha256", "")) for r in assets):
        errors.append("a GitHub asset row lacks a sha256 digest")
    mc = got.get("manifest_crosscheck", {})
    if not all(mc.values()):
        errors.append(f"GitHub manifest/SHA256SUMS crosscheck fails: {mc}")
    if current:
        gh_rel_now = github_release()
        gh_sum_now = parse_sha256sums(read_bytes(f"{GH_INDEX}/SHA256SUMS"))
        expected_assets = github_assets(gh_rel_now, gh_sum_now)
        if assets != expected_assets:
            errors.append("GitHub asset checksum binding is not current")
    else:
        expected_assets = None

    hfgot = rep.get("checksum_binding", {}).get("huggingface_dataset", {})
    if hfgot.get("plan_manifest_sha256") != hfgot.get("manifest_sha256"):
        errors.append("HF plan names another manifest digest inside the package")
    if hfgot.get("plan_sha256sums_sha256") != hfgot.get("sha256sums_sha256"):
        errors.append("HF plan names another SHA256SUMS digest inside the package")
    root_pairs = [
        {"path": r.get("path", ""), "sha256": r.get("sha256", "")}
        for r in hfgot.get("root_files", [])
    ]
    if hfgot.get("root_file_aggregate_sha256") != aggregate_digest(root_pairs):
        errors.append("HF root-file aggregate digest is wrong")
    remote_binding = hfgot.get("remote_observation_binding", {})
    if remote_binding.get("is_a_committed_observation_not_a_live_read") is not True:
        errors.append("HF remote observation is not labelled as committed rather than live")
    if current:
        hf_sum_now = sha256(read_bytes(f"{HF_INDEX}/SHA256SUMS"))
        hf_man_now = sha256(read_bytes(f"{HF_INDEX}/MANIFEST.json"))
        if hfgot.get("manifest_sha256") != hf_man_now or hfgot.get("sha256sums_sha256") != hf_sum_now:
            errors.append("HF checksum binding does not match the committed index")
        remote_now = read_json(f"{HF_INDEX}/REMOTE_STATE.json")
        for key in ("exists", "private", "sha", "observed_at", "n_files", "listing_check", "tags"):
            if remote_binding.get(key) != remote_now.get(key):
                errors.append(f"HF remote observation binding moved: {key}")

    verification = rep.get("post_publication_verification_design", {})
    if verification.get("design_not_executed") is not True:
        errors.append("post-publication verification design claims execution")
    if verification.get("independent_target_verification") is not True:
        errors.append("post-publication verification lost target independence")
    if "exact equality" not in verification.get("acceptance_rule", ""):
        errors.append("post-publication verification lost exact-equality acceptance")
    gh_verify = verification.get("github_release", {})
    hf_verify = verification.get("huggingface_dataset", {})
    if gh_verify.get("verification_node") != "github_post_verify":
        errors.append("GitHub verification design is detached from its DAG node")
    if hf_verify.get("verification_node") != "hf_post_verify":
        errors.append("HF verification design is detached from its DAG node")
    if gh_verify.get("requires_owner_tag_substitution") is not True:
        errors.append("GitHub verification no longer requires the owner tag substitution")
    if gh_verify.get("planned_asset_count") != len(assets):
        errors.append("GitHub verification asset count is not the checksum-binding count")
    if hf_verify.get("planned_file_count") != hfgot.get("planned_file_count"):
        errors.append("HF verification file count is not the checksum-binding count")
    if hf_verify.get("planned_bytes") != hfgot.get("planned_bytes"):
        errors.append("HF verification byte count is not the checksum-binding count")
    gh_check_ids = sorted(row.get("id") for row in gh_verify.get("checks", []))
    if gh_check_ids != sorted(
        ("release_identity", "asset_set_exactness", "asset_byte_exactness", "release_manifest_consistency")
    ):
        errors.append("GitHub post-publication checks are not the designed exact checks")
    hf_check_ids = sorted(row.get("id") for row in hf_verify.get("checks", []))
    if hf_check_ids != sorted(
        (
            "receipt_integrity",
            "tag_topology",
            "round_trip_byte_exactness",
            "file_set_and_persistence_boundary",
            "viewer_and_public_access",
        )
    ):
        errors.append("HF post-publication checks are not the designed exact checks")
    for target_name, target_verify in (
        ("GitHub", gh_verify),
        ("HF", hf_verify),
    ):
        read_policy = target_verify.get("read_credential_policy", {})
        if read_policy.get("public_unauthenticated_read_first") is not True:
            errors.append(f"{target_name} verification does not use public unauthenticated reads first")
        if read_policy.get("write_credential_required_for_verification") is not False:
            errors.append(f"{target_name} verification requires a write credential")
        if read_policy.get("write_credential_must_not_be_used_for_verification") is not True:
            errors.append(f"{target_name} verification permits the write credential")
        if not target_verify.get("negative_controls"):
            errors.append(f"{target_name} verification lacks negative controls")
        if not target_verify.get("does_not_prove"):
            errors.append(f"{target_name} verification lacks non-proof boundaries")
        if not target_verify.get("evidence_record_fields"):
            errors.append(f"{target_name} verification lacks evidence-record fields")
        for row in target_verify.get("checks", []):
            if not row.get("acceptance") or not row.get("failure_meaning"):
                errors.append(f"{target_name} verification check {row.get('id')} lacks acceptance semantics")
    verification_text = json.dumps(verification, sort_keys=True)
    for phrase in ("never credential material", "not be accepted as tag verification", "zero failures"):
        if phrase not in verification_text:
            errors.append(f"post-publication verification lost {phrase!r}")
    if current and expected_assets is not None:
        expected_verification = post_publication_verification_design(expected_assets, hf_plan_now)
        if verification != expected_verification:
            errors.append("post-publication verification design is not current")

    ev = rep.get("offline_and_dry_run_evidence", {}).get("huggingface", {})
    dry = ev.get("dry_run_replay", {})
    if dry.get("hub_changed") is not False:
        errors.append("HF dry run does not record an unchanged hub")
    if dry.get("marked_token_in_output_or_files") is not False:
        errors.append("HF dry run no longer records token containment")
    if (dry.get("requests") or {}).get("with_authorization") != 0:
        errors.append("HF dry run records an authorization-bearing request")
    if (dry.get("requests") or {}).get("with_body") != 0:
        errors.append("HF dry run records a body-bearing request")
    attacks = ev.get("attack_summary", {})
    if attacks.get("all_hold") is not True or attacks.get("rows_with_the_marked_token") != 0:
        errors.append("HF attack summary is not a clean containment summary")
    cascade_ev = ev.get("builder_cascade", {})
    if cascade_ev.get("fixed_point") is not True or cascade_ev.get("manual_hash_edits") != 0:
        errors.append("HF builder-cascade summary is not a clean fixed point")
    if cascade_ev.get("uploaded") is not False:
        errors.append("HF builder-cascade summary records an upload")
    if current:
        offline_now = read_json(HF_OFFLINE)
        dry_now = offline_now["package"]["dry_run_replay"]
        if dry.get("requests") != dry_now["requests"]:
            errors.append("HF dry-run request evidence is not current")
        if attacks != offline_now["attacks"]["summary"]:
            errors.append("HF attack summary is not current")
        if ev.get("cross_gzip_summary") != read_json(HF_CROSS_GZIP)["summary"]:
            errors.append("HF cross-gzip semantic summary is not current")
        cascade_now = read_json(HF_CASCADE)
        for key in ("fixed_point", "manual_hash_edits", "uploaded"):
            if cascade_ev.get(key) != cascade_now.get(key):
                errors.append(f"HF builder-cascade semantic field moved: {key}")
        viewer_now = read_json(HF_VIEWER)["verdict"]
        viewer_ev = ev.get("viewer_loadability", {})
        for key in ("controls_hold", "runs_completed", "every_measured_version_loads_every_config"):
            if viewer_ev.get(key) != viewer_now.get(key):
                errors.append(f"HF viewer-loadability semantic field moved: {key}")

    probe = rep.get("offline_and_dry_run_evidence", {}).get("github", {}).get("cli_probe", {})
    if probe.get("measured") is not True:
        errors.append("GitHub CLI probe is not measured")
    else:
        for key, wanted in (
            ("external_network", False),
            ("loopback_only", True),
            ("arguments_accepted_before_release_lookup", True),
            ("connection_refused_at_loopback", True),
            ("release_created", False),
            ("asset_uploaded", False),
            ("uploaded", False),
            ("marked_token_in_output", False),
            ("probe_tag_is_a_release_tag_choice", False),
        ):
            if probe.get(key) is not wanted:
                errors.append(f"GitHub probe {key} is not {wanted}")
        probe_argv = probe.get("argv") or []
        if probe_argv[-len(assets):] != [r.get("path") for r in assets]:
            errors.append("GitHub probe argv does not end in the bound asset paths")
        if current and expected_assets is not None and probe_argv != github_command(PROBE_TAG, expected_assets):
            errors.append("GitHub probe argv is not the bound asset command with the rehearsal tag")

    contract = rep.get("credential_contract", {})
    github_contract = contract.get("github_release", {})
    ghargv = github_contract.get("operator_command_argv_template") or []
    if OWNER_TAG_PLACEHOLDER not in ghargv:
        errors.append("GitHub operator command does not carry the owner tag placeholder")
    if GH_REPO not in ghargv or "--target" not in ghargv:
        errors.append("GitHub operator command does not bind repository and target")
    if any("--token" in x for x in ghargv):
        errors.append("GitHub operator command carries a token option")
    materialize = github_contract.get("materialize_commands", [])
    if not any("--ref " + str(source) in x for x in materialize):
        errors.append("GitHub release materialize commands are not bound to the source commit")
    if "not the repository root" not in github_contract.get("working_directory", ""):
        errors.append("GitHub working-directory boundary is absent")
    if current and expected_assets is not None:
        if ghargv != github_command(OWNER_TAG_PLACEHOLDER, expected_assets):
            errors.append("GitHub operator command template is not the bound command")
        expected_materialize = [
            "uv run python scripts/build_release.py build --ref " + str(source) + " --out dist/release",
            "uv run python scripts/build_release.py verify --dir dist/release --index " + GH_INDEX,
        ]
        if materialize != expected_materialize:
            errors.append("GitHub release materialize commands are not current")

    if scan_secrets(rep):
        errors.append("credential-shaped material appears in the report")
    all_commands = []
    for step in contract.get("huggingface_dataset", {}).get("planned_steps", []):
        all_commands.append(step.get("command", ""))
    all_commands.append(github_contract.get("operator_command_shell_template", ""))
    for node in dag.get("nodes", []):
        all_commands.extend(node.get("commands", []))
        if node.get("command"):
            all_commands.append(node["command"])
        if node.get("command_argv_template"):
            all_commands.append(shlex.join(node["command_argv_template"]))
    for cmd in all_commands:
        low = cmd.lower()
        if "arxiv" in low or "--token" in low or MARK in cmd:
            errors.append(f"unsafe or out-of-scope command material: {cmd[:80]}")
    if scan_secrets(render(rep)):
        errors.append("credential-shaped material appears in the rendering")
    return errors


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def build_files() -> dict[str, Any]:
    rep = build()
    errors = validate_report(rep, current=True)
    if errors:
        raise SystemExit("refusing to write an invalid publication evidence package: " + "; ".join(errors))
    write_atomic(REPORT, canon(rep))
    write_atomic(DOC, render(rep).encode())
    return rep


def check(current: bool = False) -> int:
    if not REPORT.is_file() or not DOC.is_file():
        print("publication evidence package is absent")
        return 2
    try:
        rep = json.loads(REPORT.read_text())
    except ValueError as exc:
        print(f"publication evidence package is not JSON: {exc}")
        return 2
    errors = validate_report(rep, current=current)
    if DOC.read_text() != render(rep):
        errors.append("the Markdown rendering is not the rendering of the JSON report")
    if errors:
        print("publication evidence package check failed:")
        for e in errors:
            print(f"- {e}")
        return 1
    mode = "current" if current else "integrity"
    print(
        f"publication evidence package: {mode} ok — GitHub/HF only; "
        "no upload, credential or owner decision"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", nargs="?", default="build", choices=("build", "check"))
    ap.add_argument("--current", action="store_true", help="check: also compare the snapshot with the moving committed inputs")
    args = ap.parse_args(argv)
    if args.command == "check":
        return check(current=args.current)
    rep = build_files()
    print(
        "wrote "
        f"{REPORT_REL} and {DOC_REL}; upload_performed={rep['publication_state']['upload_performed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
