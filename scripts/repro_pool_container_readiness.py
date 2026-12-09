"""Container-evidence readiness at the wave-17 integration head, without promotion.

    uv run python scripts/repro_pool_container_readiness.py write
    uv run python scripts/repro_pool_container_readiness.py check

The report separates three things that are easy to confuse:

  * evidence: the tracked container receipts, classified against the fixed
    wave-17 integrated head by the D237 matrix rules;
  * procedure: whether this tree contains a guarded local/full-pool/manual
    hosted route that could produce evidence when somebody runs it; and
  * independence: whether any third-party execution exists. None does, and a
    self-reported GitHub-hosted run would still not be third-party evidence.

The artifact is deterministic and timestamp-free. `check` recomputes both the
JSON and its Markdown rendering byte-for-byte. It runs no docker, no Tesseract
and no world regeneration.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "malha.repro_pool_container_readiness/1"
W17_INTEGRATED_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
W17_LABEL = "wave-17 integrated head"
OUT_JSON = ROOT / "results" / "repro" / "pool_env" / "container_evidence_readiness_w17.json"
OUT_MD = ROOT / "results" / "repro" / "pool_env" / "container_evidence_readiness_w17.md"
WORKFLOW = ROOT / ".github" / "workflows" / "repro-pool-container.yml"
WORKFLOW_REL = ".github/workflows/repro-pool-container.yml"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("repro_pool_container_for_readiness", ROOT / "scripts" / "repro_pool_container.py")
V = _load("repro_pool_evidence_for_readiness", ROOT / "scripts" / "repro_pool_evidence.py")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(*args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=False)
    return r.stdout.decode().strip() if r.returncode == 0 else None


def _file_text(path: Path) -> str:
    return path.read_text() if path.exists() else ""


def _without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _harness_version_at(commit: str) -> int | None:
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:scripts/repro_pool_container.py"],
                       capture_output=True, check=False)
    if r.returncode != 0:
        return None
    m = re.search(rb"^HARNESS_VERSION = (\d+)$", r.stdout, re.MULTILINE)
    return int(m.group(1)) if m else None


def workflow_facts() -> dict:
    """Static facts of the manual hosted route. This is a wiring audit, not a
    YAML execution and not evidence that the route ever ran."""
    text = _file_text(WORKFLOW)
    active = _without_comments(text)
    header = active.split("\njobs:", 1)[0]
    requirements = {
        "workflow_file_present": bool(text),
        "manual_dispatch_only": "workflow_dispatch:" in header and "push:" not in header
        and "pull_request:" not in header,
        "exact_commit_input": "commit:" in header and "Exact 40-hex commit" in text
        and "^[0-9a-f]{40}$" in text,
        "checks_out_input_commit": "ref: ${{ inputs.commit }}" in text,
        "python_version_pinned": "actions/setup-python@v5" in text and 'python-version: "3.12"' in text,
        "scope_choice_sample_or_full": "scope:" in header and "- sample" in text and "- full" in text,
        "full_pool_confirmation_required": "REGENERATE-EVERY-SELECTED-WORLD" in text
        and "scope=full requires the exact confirmation string" in text,
        "harness_v3_guard": "HARNESS_VERSION = (\\d+)" in text and "int(m.group(1)) < 3" in text,
        "exact_checkout_guard": 'test "$(git rev-parse HEAD)" = "$INPUT_COMMIT"' in text,
        "builds_through_harness": "python3 scripts/repro_pool_container.py build" in text,
        "runs_through_harness": "python3 scripts/repro_pool_container.py run $args" in text,
        "receipt_shape_checked": "python3 scripts/repro_pool_container.py check" in text,
        "requested_outcome_enforced": "reproduced_full" in text and "reproduced_sample" in text
        and "container outcome is" in text,
        "github_runner_metadata_enforced": '!= "github-actions"' in text,
        "artifact_uploaded": "actions/upload-artifact@v4" in text
        and "hosted_container_receipt.json" in text,
        "no_push_or_pull_request_write": all(x not in active for x in (
            "git push", "docker push", "gh pr", "gh release", "contents: write")),
    }
    missing = [k for k, ok in requirements.items() if not ok]
    return {
        "path": WORKFLOW_REL,
        "sha256": _sha256(text.encode()) if text else None,
        "requirements": requirements,
        "missing_requirements": missing,
        "procedure_status": "wired_manual_only" if text and not missing else "not_ready",
        "reading": ("this manual workflow is wiring only; it contributes no hosted container "
                    "evidence unless this manual route later runs and leaves a valid receipt"),
    }


def harness_facts() -> dict:
    script = ROOT / "scripts" / "repro_pool_container.py"
    text = script.read_text()
    return {
        "path": "scripts/repro_pool_container.py",
        "sha256": _sha256(script.read_bytes()),
        "harness_version": C.HARNESS_VERSION,
        "historical_versions_accepted_as_historical": [1, 2],
        "runner_kinds_for_new_receipts": ["local", "github-actions"],
        "github_runner_is_self_reported_not_third_party": True,
        "exact_inspected_image_id_required": "the run does not name the exact inspected image id" in text,
        "mutable_tag_rejected": "the exact-image run uses the mutable image tag" in text,
        "network_none_required": "--network" in text and '"none"' in text,
        "untracked_source_refused_in_v2_and_later": "untracked_before" in text,
        "full_scope_implemented": "full" in C.SCOPES and C.INNER_FULL != C.INNER
        and "make repro-pool-full-receipt" in C.INNER_FULL,
        "sample_and_full_program_hashes_differ": C._sha256(C.INNER.encode()) != C._sha256(C.INNER_FULL.encode()),
        "reference_commit_harness_version": _harness_version_at(W17_INTEGRATED_HEAD),
    }


def thirdparty_packet_facts() -> dict:
    """Static hashes of the D271 third-party readiness packet, when present.
    Presence is procedure readiness only; no attestation exists by virtue of the schema."""
    base = ROOT / "results" / "repro" / "thirdparty_readiness"
    rels = {
        "index": "THIRD_PARTY_REPLICATION_READINESS.json",
        "independent_clone_instructions": "INDEPENDENT_CLONE.md",
        "environment_manifest_schema": "HARDWARE_ENVIRONMENT_MANIFEST.schema.json",
        "external_attestation_schema": "EXTERNAL_ATTESTATION.schema.json",
    }
    files = {}
    missing = []
    for key, name in rels.items():
        path = base / name
        if path.is_file():
            files[key] = {"path": f"results/repro/thirdparty_readiness/{name}",
                          "sha256": _sha256(path.read_bytes())}
        else:
            missing.append(name)
    return {"path": "results/repro/thirdparty_readiness/", "files": files,
            "missing_files": missing,
            "procedure_status": "schema_and_instructions_present" if not missing else "incomplete",
            "contains_no_attestation": not (base / "ATTESTATION.json").exists(),
            "execution_evidence": False}


def pool_facts() -> dict:
    slices = []
    total = 0
    for sl in C._env_module().SLICES:
        path = ROOT / "results" / "v22" / "pool" / sl / "POOL_MANIFEST.json"
        m = json.loads(path.read_text())
        worlds = m.get("world_hashes") or {}
        total += len(worlds)
        slices.append({
            "slice": sl,
            "worlds_in_committed_manifest": len(worlds),
            "design_sha256": m.get("design_sha256"),
            "manifest_sha256": _sha256(path.read_bytes()),
        })
    return {"slices": slices, "total_worlds_in_selected_slices": total}


def build_report() -> dict:
    matrix = V.build_matrix(W17_INTEGRATED_HEAD, W17_LABEL)
    rows = matrix["rows"]
    claims = matrix["claims"]
    exact_sample = claims["exact_reference_sample_local_container_reproduction"]
    exact_full = claims["exact_reference_full_pool_local_container_reproduction"]
    current_sample = any(
        r["outcome"] == "reproduced_sample" and r["inputs_current_at_reference"] for r in rows)
    current_hosted_full = claims["current_input_full_pool_hosted_container_reproduction_at_reference"]
    workflow = workflow_facts()
    harness = harness_facts()
    reference_v = harness["reference_commit_harness_version"]
    current_sample_files = [
        row["file"].removeprefix("results/repro/pool_env/")
        for row in rows
        if row["outcome"] == "reproduced_sample" and row["inputs_current_at_reference"]
    ]
    current_sample_text = (
        "The current-input sample receipts (" + ", ".join(current_sample_files) + ") are "
        "current-input evidence at that reference only because none of the pool input paths "
        "differs; they are not exact-reference execution."
        if current_sample_files else
        "No tracked sample receipt is current-input evidence at that reference."
    )
    hosted_reading = (
        "A tracked wave-24 GitHub-hosted sample row is separate exact-commit hosted evidence at its own later commit and current-input evidence at this reference; it is not exact wave-17 execution or third-party evidence."
        if claims["hosted_container_reproduction_in_tracked_container_receipts"] else
        "No tracked GitHub-hosted container reproduction receipt exists; hosted procedure readiness remains non-execution."
    )
    hosted_full_files = [
        row["file"].removeprefix("results/repro/pool_env/")
        for row in rows
        if row["outcome"] == "reproduced_full" and row["runner_kind"] == "github-actions"
        and row["inputs_current_at_reference"]
    ]
    hosted_full_historical_files = [
        row["file"].removeprefix("results/repro/pool_env/")
        for row in rows
        if row["outcome"] == "reproduced_full" and row["runner_kind"] == "github-actions"
        and not row["inputs_current_at_reference"]
    ]
    hosted_full_reading = (
        "The tracked GitHub-hosted full-pool rows (" + ", ".join(hosted_full_files) + ") are exact full-pool evidence only at their own commits and current-input evidence at this reference; they are not exact wave-17 execution, third-party evidence, independent-operator evidence or arbitrary-machine evidence."
        if hosted_full_files else
        "No tracked GitHub-hosted full-pool row is current-input evidence at this reference."
    )
    if hosted_full_historical_files:
        hosted_full_reading += (
            " The tracked GitHub-hosted full-pool rows (" + ", ".join(hosted_full_historical_files) +
            ") are not current-input evidence at this reference because pool input paths differ; they remain exact full-pool evidence only at their own commits."
        )
    statuses = {
        "local_sample_container_at_reference": (
            "current_input_evidence_not_exact" if current_sample and not exact_sample else
            "exact_evidence" if exact_sample else "absent"),
        "local_full_pool_container": (
            "procedure_ready_not_executed" if harness["full_scope_implemented"] and not exact_full
            else "exact_evidence" if exact_full else "not_ready"),
        "manual_hosted_container": (
            "procedure_ready_not_run" if workflow["procedure_status"] == "wired_manual_only" else "not_ready"),
        "tracked_hosted_container_evidence": (
            "tracked_evidence_present" if claims[
                "hosted_container_reproduction_in_tracked_container_receipts"] else "absent"),
        "manual_hosted_container_at_wave17_reference_commit": (
            "not_ready_reference_harness_predates_hosted_runner_metadata"
            if reference_v is not None and reference_v < 3 else "procedure_ready_not_run"),
        "current_input_full_pool_hosted_container": (
            "current_input_evidence_not_exact" if current_hosted_full else "absent"),
        "third_party_container": "absent_no_submission_or_independent_attestation",
    }
    return {
        "schema": SCHEMA,
        "what": "container-evidence readiness at the wave-17 integration head: tracked evidence, "
                "procedure wiring and absence boundaries, with no sample promoted to full pool",
        "reference": {"label": W17_LABEL, "commit": W17_INTEGRATED_HEAD,
                      "tree": matrix["reference"]["tree"]},
        "evidence_at_reference": {
            "matrix": matrix,
            "exact_reference_sample_local_container": exact_sample,
            "current_input_sample_local_container": current_sample,
            "exact_reference_full_pool_local_container": exact_full,
            "current_input_full_pool_hosted_container": current_hosted_full,
            "hosted_container_reproduction": claims[
                "hosted_container_reproduction_in_tracked_container_receipts"],
            "third_party_container_reproduction": claims[
                "third_party_container_reproduction_in_tracked_container_receipts"],
        },
        "pool": pool_facts(),
        "procedure": {
            "harness": harness,
            "manual_hosted_workflow": workflow,
            "third_party_minimum_package": {
                "status": "schema_and_instructions_ready_no_evidence",
                "readiness_packet": thirdparty_packet_facts(),
                "required_of_an_independent_operator": [
                    "run the container harness on the operator's own machine at a named exact commit",
                    "preserve the unedited container receipt, capture journal, command log and raw environment observation",
                    "complete the hardware/environment manifest and external attestation schema in results/repro/thirdparty_readiness/",
                    "do not relabel a sample as full-pool evidence or a self-hosted run as third-party evidence",
                    "submit the receipt and attestation out of band; schema validity alone is not verification or tracked evidence",
                ],
            },
        },
        "status": statuses,
        "reading": [
            "No tracked container receipt is an exact-reference run of the wave-17 integrated head.",
            current_sample_text,
            "A manual hosted workflow and harness support are procedure readiness, not hosted evidence. The workflow was not run by writing this artifact.",
            "No exact-reference full-pool container execution exists at the wave-17 reference; a tracked full-pool receipt of another commit is not exact wave-17 evidence, and sample rows never count as full-pool reproduction.",
            "A GitHub-hosted run is never third-party confirmation by itself; receipt preservation and Actions API corroboration are separate evidence questions.",
            hosted_reading,
            hosted_full_reading,
        ],
    }


def render_json(report: dict) -> str:
    return json.dumps(report, indent=1) + "\n"


def render_md(report: dict) -> str:
    ev = report["evidence_at_reference"]
    st = report["status"]
    proc = report["procedure"]
    pool = report["pool"]
    matrix_rows = ev["matrix"]["rows"]
    manual_boundary = (
        "manual wiring is not execution and is not the separate push-triggered row"
        if ev["hosted_container_reproduction"] else
        "workflow wiring is not hosted evidence"
    )
    tracked_boundary = (
        "separate push-triggered sample evidence is exact only at its own commit"
        if ev["hosted_container_reproduction"] else
        "no tracked hosted receipt exists"
    )
    hosted_wiring_tail = (
        "This manual workflow itself remains unexecuted wiring here; the tracked wave-24 "
        "hosted row comes from a separate branch-scoped push-triggered workflow and remains "
        "sample-scope GitHub-hosted evidence, not third-party confirmation."
        if ev["hosted_container_reproduction"] else
        "Until a run leaves a valid artifact, it is readiness only. A valid future "
        "GitHub-hosted receipt would remain self-reported hosted evidence, not third-party confirmation."
    )
    lines = [
        "# Container-evidence readiness at the wave-17 integration head",
        "",
        "Generated by `scripts/repro_pool_container_readiness.py`; do not edit by hand.",
        "This is a readiness and absence report, not a reproduction receipt. It runs no docker,",
        "no Tesseract and no world regeneration.",
        "",
        f"Reference: `{report['reference']['commit']}` ({report['reference']['label']}).",
        "",
        "## Evidence state",
        "",
        "| question | answer |",
        "|---|---|",
        f"| exact-reference sample local container reproduction | `{str(ev['exact_reference_sample_local_container']).lower()}` |",
        f"| current-input sample local container evidence | `{str(ev['current_input_sample_local_container']).lower()}` |",
        f"| exact-reference full-pool local container reproduction | `{str(ev['exact_reference_full_pool_local_container']).lower()}` |",
        f"| current-input full-pool hosted container evidence | `{str(ev['current_input_full_pool_hosted_container']).lower()}` |",
        f"| hosted container reproduction in tracked receipts | `{str(ev['hosted_container_reproduction']).lower()}` |",
        f"| third-party container reproduction in tracked receipts | `{str(ev['third_party_container_reproduction']).lower()}` |",
        "",
        "## Procedure readiness",
        "",
        "| route | status | boundary |",
        "|---|---|---|",
        f"| local sample at reference | `{st['local_sample_container_at_reference']}` | current-input evidence is not exact-reference execution |",
        f"| local full pool | `{st['local_full_pool_container']}` | implemented procedure is not a run |",
        f"| manual hosted container | `{st['manual_hosted_container']}` | {manual_boundary} |",
        f"| tracked hosted container evidence | `{st['tracked_hosted_container_evidence']}` | {tracked_boundary} |",
        f"| current-input hosted full pool | `{st['current_input_full_pool_hosted_container']}` | current-input evidence is not exact-reference execution |",
        f"| manual hosted at the wave-17 reference | `{st['manual_hosted_container_at_wave17_reference_commit']}` | the reference tree's harness predates hosted-runner metadata |",
        f"| third-party container | `{st['third_party_container']}` | no independent operator submission exists |",
        "",
        "## Tracked container rows at the reference",
        "",
        "| receipt | commit | outcome | scope | relation | class |",
        "|---|---|---|---|---|---|",
    ]
    for row in matrix_rows:
        lines.append(
            f"| `{Path(row['file']).name}` | `{row['git_commit'][:12]}` | `{row['outcome']}` | "
            f"`{row['effective_scope']}` | `{row['reference_relation']}` | `{row['evidence_class']}` |")
    lines += [
        "",
        "## Pool size the full scope names",
        "",
        "| slice | worlds in committed manifest |",
        "|---|---:|",
    ]
    for sl in pool["slices"]:
        lines.append(f"| `{sl['slice']}` | {sl['worlds_in_committed_manifest']} |")
    lines += [
        f"| total | {pool['total_worlds_in_selected_slices']} |",
        "",
        "## Hosted workflow wiring",
        "",
        f"Workflow `{proc['manual_hosted_workflow']['path']}` has status "
        f"`{proc['manual_hosted_workflow']['procedure_status']}`. Missing static requirements: "
        + (", ".join(proc["manual_hosted_workflow"]["missing_requirements"]) or "none") + ".",
        "",
        "The workflow is manual-only, requires an exact 40-hex commit, refuses a pre-v3 harness,",
        "requires an explicit confirmation before the full scope, checks the exact checkout, builds",
        "through the container harness, checks the receipt shape, enforces the requested outcome,",
        "and uploads the receipt as an artifact. It does not push an image, commit a receipt, open",
        "a pull request or publish anything. " + hosted_wiring_tail,
        "",
        "## Reading",
        "",
    ]
    lines += [f"- {x}" for x in report["reading"]]
    return "\n".join(lines) + "\n"


def semantic_problems(report: dict) -> list[str]:
    bad = []
    if report.get("schema") != SCHEMA:
        bad.append("schema mismatch")
    ev = report.get("evidence_at_reference") or {}
    matrix = ev.get("matrix") or {}
    rows = matrix.get("rows") or []
    exact_rows = [r for r in rows if r.get("exact_reference_commit") and
                  r.get("outcome") == "reproduced_sample"]
    if bool(exact_rows) != ev.get("exact_reference_sample_local_container"):
        bad.append("exact-reference sample status does not follow from rows")
    if any(r.get("effective_scope") != "full" and r.get("counts_as_full_pool_reproduction")
           for r in rows):
        bad.append("a sample row counts as full-pool evidence")
    workflow = (report.get("procedure") or {}).get("manual_hosted_workflow") or {}
    if workflow.get("procedure_status") == "wired_manual_only" and workflow.get("missing_requirements"):
        bad.append("the hosted workflow is called wired with missing requirements")
    if ev.get("third_party_container_reproduction"):
        bad.append("third-party evidence appeared in tracked container receipts despite the absence status")
    status = report.get("status") or {}
    if status.get("third_party_container") != "absent_no_submission_or_independent_attestation":
        bad.append("the third-party status is not the absence status")
    if bool(ev.get("hosted_container_reproduction")) != (status.get("tracked_hosted_container_evidence") == "tracked_evidence_present"):
        bad.append("the tracked hosted-evidence status does not follow from the matrix")
    current_hosted_full_rows = any(
        r.get("outcome") == "reproduced_full" and r.get("runner_kind") == "github-actions"
        and r.get("inputs_current_at_reference") for r in rows)
    if ev.get("current_input_full_pool_hosted_container") is not current_hosted_full_rows:
        bad.append("the current-input hosted full-pool bit does not follow from the rows")
    want_full_status = "current_input_evidence_not_exact" if current_hosted_full_rows else "absent"
    if status.get("current_input_full_pool_hosted_container") != want_full_status:
        bad.append("the current-input hosted full-pool status does not follow from the rows")
    if status.get("manual_hosted_container") == "tracked_evidence_present":
        bad.append("the manual hosted route is conflated with separate tracked hosted evidence")
    if status.get("local_full_pool_container") == "procedure_ready_not_executed" and \
            ev.get("exact_reference_full_pool_local_container"):
        bad.append("full-pool evidence is both present and merely procedural")
    package = ((report.get("procedure") or {}).get("third_party_minimum_package") or {})
    if package.get("status") != "schema_and_instructions_ready_no_evidence":
        bad.append("the third-party package is not typed as schema/instructions ready with no evidence")
    packet = package.get("readiness_packet") or {}
    if packet.get("procedure_status") != "schema_and_instructions_present" or packet.get("missing_files"):
        bad.append("the third-party readiness packet is incomplete")
    if packet.get("execution_evidence") is not False or packet.get("contains_no_attestation") is not True:
        bad.append("the third-party readiness packet is misread as execution evidence or an attestation")
    return bad


def check_files() -> list[str]:
    if not OUT_JSON.exists() or not OUT_MD.exists():
        return ["the readiness JSON or Markdown is absent"]
    try:
        report = json.loads(OUT_JSON.read_text())
    except json.JSONDecodeError as exc:
        return [f"the readiness JSON does not parse: {exc}"]
    try:
        expected = build_report()
    except ValueError as exc:
        return [str(exc)]
    bad = []
    if expected != report:
        bad.append("the readiness JSON is not the deterministic rendering of this tree and its receipts")
    if OUT_MD.read_text() != render_md(report):
        bad.append("the readiness Markdown is not the rendering of the readiness JSON")
    bad += semantic_problems(report)
    text = OUT_JSON.read_text() + OUT_MD.read_text()
    if "/home/" in text or "/Users/" in text:
        bad.append("the readiness artifact holds a home path")
    return bad


def cmd_write(a) -> int:
    report = build_report()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(render_json(report))
    OUT_MD.write_text(render_md(report))
    print(f"repro_pool_container_readiness: wrote {OUT_JSON} and {OUT_MD}; "
          f"exact-reference sample {report['evidence_at_reference']['exact_reference_sample_local_container']}, "
          f"hosted evidence {report['evidence_at_reference']['hosted_container_reproduction']}; "
          "procedure readiness is not execution evidence")
    return 0


def cmd_check(a) -> int:
    bad = check_files()
    for b in bad:
        print(f"repro_pool_container_readiness check: {b}", file=sys.stderr)
    if bad:
        return 1
    report = json.loads(OUT_JSON.read_text())
    print("repro_pool_container_readiness check: ok: readiness and evidence boundaries are current; "
          f"local full-pool status {report['status']['local_full_pool_container']}, "
          f"manual hosted status {report['status']['manual_hosted_container']}, "
          f"tracked hosted evidence status {report['status']['tracked_hosted_container_evidence']}; "
          "the manual workflow is not execution, and any tracked hosted row remains separately bounded")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.set_defaults(fn=cmd_write)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
