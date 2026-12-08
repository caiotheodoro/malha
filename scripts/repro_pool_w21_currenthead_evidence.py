"""Exact wave-21-head local container sample evidence, without promotion.

    uv run python scripts/repro_pool_w21_currenthead_evidence.py write-static-inputs
    uv run python scripts/repro_pool_w21_currenthead_evidence.py check

D298 adds exact wave-21-head operator execution evidence: the wave-21 integrated head
`16671503b1ac61336ab27584fafa1973010d8dcc`. The static inputs are the generated
execution packet and the container-evidence matrix at that reference. The execution
evidence itself is the preserved receipt, local binding and operator report written
only by an explicit run of `scripts/repro_pool_operator_execution.py local-sample`.

`check` is offline. It recomputes the packet and matrix byte-for-byte, reuses the
D273 operator-artifact checks, and requires the wave-21 row to be exact-reference
local sample container evidence. It never turns that sample into full-pool,
hosted or third-party evidence. A separate wave-24 GitHub-hosted sample row is
classified as later current-input hosted evidence only; it is neither the exact
wave-21 row nor third-party evidence. It runs no docker, contacts no GitHub API,
runs no Tesseract and regenerates no world.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISION = "D298"
LANE = "container-replication-currenthead-deepening"
W21_INTEGRATED_HEAD = "16671503b1ac61336ab27584fafa1973010d8dcc"
W21_LABEL = "wave-21 integrated head"
W21_DISPATCH_REF = "hillclimb/w21-integrated-malha"
PACKET_ROOT = ROOT / "results" / "repro" / "pool_env" / "execution_packet_w21"
MATRIX = ROOT / "results" / "repro" / "pool_env" / "container_evidence_matrix_w21.json"
RECEIPT = ROOT / "results" / "repro" / "pool_env" / "container_receipt_w21_operator_sample.json"
OPERATOR_ROOT = ROOT / "results" / "repro" / "pool_env" / "operator_execution_w21"
REPORT = OPERATOR_ROOT / "OPERATOR_EXECUTION.json"
BINDING = OPERATOR_ROOT / "LOCAL_BINDING.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("repro_pool_execution_packet_for_w21", ROOT / "scripts" / "repro_pool_execution_packet.py")
O = _load("repro_pool_operator_execution_for_w21", ROOT / "scripts" / "repro_pool_operator_execution.py")
V = _load("repro_pool_evidence_for_w21", ROOT / "scripts" / "repro_pool_evidence.py")


def write_packet() -> None:
    files = P.build_bundle(commit=W21_INTEGRATED_HEAD, label=W21_LABEL,
                           dispatch_ref=W21_DISPATCH_REF)
    for rel, text in sorted(files.items()):
        path = PACKET_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if rel.endswith(".sh"):
            path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_matrix() -> None:
    matrix = V.build_matrix(W21_INTEGRATED_HEAD, W21_LABEL)
    MATRIX.parent.mkdir(parents=True, exist_ok=True)
    MATRIX.write_text(V.render(matrix))


def packet_problems() -> list[str]:
    return P.bundle_problems(PACKET_ROOT, commit=W21_INTEGRATED_HEAD,
                             label=W21_LABEL, dispatch_ref=W21_DISPATCH_REF)


def operator_problems() -> list[str]:
    return O.artifact_problems(REPORT, BINDING, RECEIPT, PACKET_ROOT / "sample")


def matrix_problems() -> list[str]:
    return V.check_matrix(MATRIX)


def semantic_problems() -> list[str]:
    """Lane-specific separation: exact local sample present; exact full and third-party absent, with later hosted evidence kept separate."""
    bad = []
    try:
        matrix = json.loads(MATRIX.read_text())
        report = json.loads(REPORT.read_text())
        receipt = json.loads(RECEIPT.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return [f"a wave-21 evidence artifact cannot be read: {exc}"]
    claims = matrix.get("claims") or {}
    if claims.get("exact_reference_sample_local_container_reproduction") is not True:
        bad.append("the wave-21 matrix does not record exact-reference local sample evidence")
    if claims.get("exact_reference_full_pool_local_container_reproduction") is not False:
        bad.append("the wave-21 matrix records exact-reference full-pool evidence")
    absent = claims.get("tracked_container_evidence_absent_at_reference") or []
    for name in ("full_pool_container_reproduction", "third_party_execution"):
        if name not in absent:
            bad.append(f"the wave-21 matrix does not keep {name} absent")
    if claims.get("hosted_container_reproduction_in_tracked_container_receipts") is not True:
        bad.append("the wave-21 matrix does not record the separate tracked hosted sample evidence")
    rows = matrix.get("rows") or []
    hosted = next((r for r in rows if r.get("file") ==
                   "results/repro/pool_env/container_receipt_w24_hosted_sample.json"), None)
    if hosted is None:
        bad.append("the separate wave-24 hosted sample receipt has no wave-21 matrix row")
    else:
        if hosted.get("runner_kind") != "github-actions" or hosted.get("effective_scope") != "sample":
            bad.append("the wave-24 hosted row is not a GitHub-hosted sample row")
        if hosted.get("reference_relation") != "same_inputs_as_reference":
            bad.append("the wave-24 hosted row is not classified as current-input non-exact evidence at wave 21")
        if hosted.get("counts_as_full_pool_reproduction") is not False:
            bad.append("the wave-24 hosted sample row counts as full-pool evidence")
    receipt_rel = str(RECEIPT.relative_to(ROOT))
    row = next((r for r in rows if r.get("file") == receipt_rel), None)
    if row is None:
        bad.append("the wave-21 receipt has no matrix row")
    else:
        if row.get("reference_relation") != "exact_reference_commit":
            bad.append("the wave-21 receipt row is not exact-reference evidence")
        if row.get("evidence_class") != "exact_reference_sample_local_container":
            bad.append("the wave-21 receipt row is not classified as exact local sample container evidence")
        if row.get("counts_as_full_pool_reproduction") is not False:
            bad.append("the wave-21 sample row counts as full-pool evidence")
        if row.get("runner_kind") != "local" or row.get("effective_scope") != "sample":
            bad.append("the wave-21 row is not a local sample row")
    if receipt.get("git_commit") != W21_INTEGRATED_HEAD:
        bad.append("the wave-21 receipt commit is not the wave-21 integrated head")
    if receipt.get("outcome") != "reproduced_sample" or receipt.get("pool_scope") != "sample":
        bad.append("the wave-21 receipt is not a reproduced sample")
    reference = report.get("reference") or {}
    if reference.get("commit") != W21_INTEGRATED_HEAD or reference.get("label") != W21_LABEL:
        bad.append("the operator report does not name the wave-21 integrated head")
    boundary = report.get("evidence_boundary") or {}
    for key in ("is_full_pool_reproduction", "is_hosted_execution", "is_third_party_execution",
                "extends_to_later_commits", "extends_to_other_machines"):
        if boundary.get(key) is not False:
            bad.append(f"the operator report boundary does not keep {key} false")
    artifacts = report.get("artifacts") or {}
    if (artifacts.get("receipt") or {}).get("path") != str(RECEIPT.relative_to(ROOT)):
        bad.append("the operator report does not name the preserved receipt by its repository path")
    if (artifacts.get("binding") or {}).get("path") != str(BINDING.relative_to(ROOT)):
        bad.append("the operator report does not name the local binding by its repository path")
    command = (report.get("operator_command") or {}).get("one_command") or ""
    packet_rel = "results/repro/pool_env/execution_packet_w21/sample"
    output_rels = (
        "results/repro/pool_env/container_receipt_w21_operator_sample.json",
        "results/repro/pool_env/operator_execution_w21/LOCAL_BINDING.json",
        "results/repro/pool_env/operator_execution_w21/OPERATOR_EXECUTION.json",
    )
    if "--execute" not in command or packet_rel not in command or any(x not in command for x in output_rels):
        bad.append("the operator report does not bind an explicit one-command execution of the wave-21 packet and outputs")
    if "--scope full" in command or "--confirm-full" in command:
        bad.append("the operator report one-command names full-pool execution")
    return bad


def all_problems() -> list[str]:
    bad = []
    bad += [f"packet: {x}" for x in packet_problems()]
    bad += [f"operator artifacts: {x}" for x in operator_problems()]
    bad += [f"matrix: {x}" for x in matrix_problems()]
    bad += semantic_problems()
    combined = ""
    for path in (RECEIPT, REPORT, BINDING, MATRIX):
        if path.is_file():
            combined += path.read_text()
    if "/home/" in combined or "/Users/" in combined:
        bad.append("a wave-21 evidence artifact holds a home path")
    return bad


def cmd_write_static_inputs(a) -> int:
    write_packet()
    write_matrix()
    print("repro_pool_w21_currenthead_evidence: wrote the execution packet and wave-21 matrix; "
          "no container, workflow or world was run")
    return 0


def cmd_check(a) -> int:
    bad = all_problems()
    for x in bad:
        print(f"repro_pool_w21_currenthead_evidence check: {x}", file=sys.stderr)
    if bad:
        return 1
    matrix = json.loads(MATRIX.read_text())
    row = next(r for r in matrix["rows"] if r["file"] == str(RECEIPT.relative_to(ROOT)))
    print("repro_pool_w21_currenthead_evidence check: ok: exact wave-21-head local sample "
          f"container evidence is bound ({row['worlds_matching']} of {row['worlds_regenerated']} "
          "regenerated sample worlds match); exact-reference full-pool and third-party evidence remain absent, "
          "while the separate wave-24 hosted sample remains current-input non-exact evidence")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write-static-inputs")
    w.set_defaults(fn=cmd_write_static_inputs)
    c = sub.add_parser("check")
    c.set_defaults(fn=cmd_check)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
