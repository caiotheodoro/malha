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
explicitly outside the package.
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

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/publication_evidence_package.py"
SCHEMA = "malha-publication-evidence-package/1"
DECISION = "D277"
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
    dry = offline["package"]["dry_run_replay"]
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "decision": DECISION,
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
    lines = [
        "# GitHub/Hugging Face publication evidence package",
        "",
        f"Generated by `{SCRIPT}` from committed artifacts; do not edit by hand.",
        f"Schema `{SCHEMA}`, decision `{DECISION}`.",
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
