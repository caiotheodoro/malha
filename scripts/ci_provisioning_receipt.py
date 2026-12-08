"""Write an explicit receipt for a CI failure before validation starts.

This is not a validation receipt and is never written when validation starts.
It exists because a hosted job can fail while installing its tools — the
wave-26 extended job did so when the micromamba endpoint returned HTTP 500 —
and an empty artifact is needlessly ambiguous. The receipt binds the failure
to the bootstrap log, records the workflow/job/tier, and states the evidence
semantics in machine-readable fields: project validation and project tests did
not run, so the outcome is infrastructure-incomplete, neither a test failure
nor green validation evidence.

The script uses only the Python standard library because the failure it
records can occur before `uv sync` has created the project environment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = "malha-ci-provisioning-receipt/1"
BOOTSTRAP_COMMAND = "bash scripts/bootstrap.sh --with-tesseract"
BOUNDARIES = [
    "project validation did not start",
    "project tests did not run",
    "this is not a test failure",
    "this is not green validation evidence",
    "a later exact-head validation run is still required",
]


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _git(root: Path, *args: str) -> str | None:
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    return p.stdout.strip() if p.returncode == 0 and p.stdout.strip() else None


def _sha256(path: Path) -> tuple[str | None, int | None]:
    if not path.is_file():
        return None, None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest(), path.stat().st_size


def classify_log(text: str) -> dict:
    """Small diagnostic facts keyed to literal log content; no inference beyond them."""
    lower = text.lower()
    micromamba = "micromamba" in lower
    http_500 = ("error: 500" in lower or "http/2 500" in lower or "http 500" in lower
                or "http error 500" in lower)
    curl_error = "curl:" in lower
    truncated_tar = "truncated" in lower and ("tar" in lower or "bzip2" in lower)
    if micromamba and (http_500 or curl_error):
        kind = "micromamba_download_error_observed"
    elif micromamba:
        kind = "micromamba_provisioning_error_observed"
    else:
        kind = "bootstrap_command_failed"
    return {"failure_kind": kind,
            "micromamba_mentioned": micromamba,
            "http_500_observed": http_500,
            "curl_error_observed": curl_error,
            "truncated_archive_error_observed": truncated_tar}


def write_receipt(root: Path, tier: str, exit_code: int, log: Path, out: Path) -> dict:
    log_sha, log_bytes = _sha256(log)
    text = log.read_text(errors="replace")[-20000:] if log.is_file() else ""
    env = os.environ
    receipt = {
        "schema": SCHEMA,
        "generated_utc": utc_now(),
        "tier": tier,
        "step": "bootstrap",
        "command": BOOTSTRAP_COMMAND,
        "exit_code": exit_code,
        "status": "infrastructure_failure_before_validation",
        "evidence_status": "incomplete_infrastructure_not_validation_red_not_green",
        "commit": env.get("GITHUB_SHA") or _git(root, "rev-parse", "HEAD"),
        "ref": env.get("GITHUB_REF"),
        "runner": "github-actions" if env.get("GITHUB_ACTIONS") == "true" else "local-or-unknown",
        "github": {"run_id": env.get("GITHUB_RUN_ID"), "job": env.get("GITHUB_JOB"),
                   "workflow": env.get("GITHUB_WORKFLOW"), "run_attempt": env.get("GITHUB_RUN_ATTEMPT")},
        "log": {"path": str(log), "sha256": log_sha, "bytes": log_bytes},
        "validation": {"started": False, "validation_receipt_written": False,
                       "tests": {"status": "not_run", "outcome": "provisioning_failed_before_pytest"},
                       "boundaries": BOUNDARIES},
        "diagnostics": classify_log(text),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, out)
    return receipt


def summary(receipt: dict) -> str:
    diag = receipt.get("diagnostics") or {}
    lines = [
        "## Provisioning infrastructure failure",
        "",
        f"- tier: `{receipt.get('tier')}`; step: `{receipt.get('step')}`; exit code: `{receipt.get('exit_code')}`",
        f"- diagnostic kind: `{diag.get('failure_kind')}`",
        "- **project validation did not start; project tests did not run**",
        "- this artifact is **not a test failure** and **not green validation evidence**",
        "- a fresh exact-head validation run remains required",
    ]
    log = receipt.get("log") or {}
    if log.get("sha256"):
        lines.append(f"- bootstrap log: `{log.get('path')}`, sha256 `{log.get('sha256')}`")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    wr = sub.add_parser("write")
    wr.add_argument("--tier", required=True, choices=["validate", "repro", "extended", "full"])
    wr.add_argument("--exit-code", required=True, type=int)
    wr.add_argument("--log", required=True, type=Path)
    wr.add_argument("--out", required=True, type=Path)
    wr.add_argument("--root", type=Path, default=Path.cwd())
    sm = sub.add_parser("summary")
    sm.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "write":
        receipt = write_receipt(args.root, args.tier, args.exit_code, args.log, args.out)
        print(json.dumps({"wrote": str(args.out), "status": receipt["status"],
                          "failure_kind": receipt["diagnostics"]["failure_kind"]}, sort_keys=True))
        return 0
    data = json.loads(args.receipt.read_text())
    if data.get("schema") != SCHEMA:
        print(f"not a {SCHEMA} receipt: {args.receipt}", file=sys.stderr)
        return 1
    print(summary(data), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
