"""D351 infrastructure-before-validation receipts and workflow wiring."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "ci_provisioning_receipt", ROOT / "scripts" / "ci_provisioning_receipt.py")
pr = importlib.util.module_from_spec(spec)
sys.modules["ci_provisioning_receipt"] = pr
spec.loader.exec_module(pr)


def test_http500_bootstrap_failure_is_infrastructure_not_a_test_result(tmp_path, monkeypatch):
    log = tmp_path / "bootstrap.log"
    log.write_text(
        "fetching micromamba 2.10.0\n"
        "curl: (22) The requested URL returned error: 500\n"
        "tar: truncated input\n")
    head = "a" * 40
    monkeypatch.setenv("GITHUB_SHA", head)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_RUN_ID", "48109241008")
    monkeypatch.setenv("GITHUB_JOB", "fresh-clone")
    out = tmp_path / "provisioning_receipt.json"
    receipt = pr.write_receipt(tmp_path, "extended", 22, log, out)
    assert json.loads(out.read_text()) == receipt
    assert receipt["schema"] == "malha-ci-provisioning-receipt/1"
    assert receipt["status"] == "infrastructure_failure_before_validation"
    assert receipt["evidence_status"] == "incomplete_infrastructure_not_validation_red_not_green"
    assert receipt["commit"] == head
    assert receipt["diagnostics"]["failure_kind"] == "micromamba_download_error_observed"
    assert receipt["diagnostics"]["http_500_observed"] is True
    assert receipt["log"]["sha256"] == hashlib.sha256(log.read_bytes()).hexdigest()
    validation = receipt["validation"]
    assert validation["started"] is False
    assert validation["validation_receipt_written"] is False
    assert validation["tests"]["status"] == "not_run"
    assert "this is not a test failure" in validation["boundaries"]
    assert "this is not green validation evidence" in validation["boundaries"]

    text = pr.summary(receipt)
    assert "project tests did not run" in text
    assert "not a test failure" in text and "not green validation evidence" in text
    assert "fresh exact-head validation run remains required" in text


def test_the_provisioner_http500_wording_is_also_classified():
    diag = pr.classify_log(
        "micromamba provisioning failed: round 1 `https://micro.mamba.pm/x`: "
        "download failed: HTTP Error 500: server error")
    assert diag["failure_kind"] == "micromamba_download_error_observed"
    assert diag["http_500_observed"] is True and diag["curl_error_observed"] is False


def test_cli_writes_and_summarizes_without_project_dependencies(tmp_path):
    log = tmp_path / "bootstrap.log"
    log.write_text("uv: network unreachable\n")
    out = tmp_path / "receipt.json"
    script = ROOT / "scripts" / "ci_provisioning_receipt.py"
    wr = subprocess.run(
        [sys.executable, str(script), "write", "--tier", "extended", "--exit-code", "1",
         "--log", str(log), "--out", str(out), "--root", str(tmp_path)],
        capture_output=True, text=True, check=False)
    assert wr.returncode == 0, wr.stderr
    sm = subprocess.run(
        [sys.executable, str(script), "summary", "--receipt", str(out)],
        capture_output=True, text=True, check=False)
    assert sm.returncode == 0, sm.stderr
    assert "infrastructure failure" in sm.stdout
    assert json.loads(out.read_text())["diagnostics"]["failure_kind"] == "bootstrap_command_failed"


def _job_block(workflow: str, job: str) -> str:
    match = re.search(rf"\n  {re.escape(job)}:\n(.*?)(?=\n  [A-Za-z0-9_-]+:\n    runs-on:|\Z)",
                      workflow, re.DOTALL)
    assert match, job
    return match.group(1)


def test_both_hosted_jobs_record_provisioning_failure_without_turning_it_into_validation():
    workflow = (ROOT / ".github/workflows/repro.yml").read_text()
    assert workflow.count("actions/cache@v4") == 2
    assert "9a97976244929bbae28fb1fae504e74a3e7e6d1932870e3a03321f01b7fbd07b" in workflow
    for job, tier in (("fresh-clone", "extended"), ("fresh-clone-tex", "full")):
        block = _job_block(workflow, job)
        assert "tee results/generated/ci/logs/bootstrap.log" in block
        assert f"ci_provisioning_receipt.py write --tier {tier}" in block
        assert "--out results/generated/ci/provisioning_receipt.json" in block
        assert "ci_provisioning_receipt.py summary" in block
        assert f"ci_validate.py run --tier {tier}" in block
        assert "if-no-files-found: warn" in block
        assert "if: always() && steps.bootstrap.outcome == 'success'" in block
        assert "if: always() && steps.bootstrap.outcome == 'failure'" in block
        provisioning_artifact = "provisioning-receipt-full-" if tier == "full" else "provisioning-receipt-"
        assert f"name: {provisioning_artifact}${{{{ github.sha }}}}" in block
        # The provisioning record is deliberately neither inside nor named as the
        # validation-receipt artifact consumed by ci_validate.py fetch/check machinery.
        assert "provisioning_receipt.json" in block
        assert "validation_receipt.json" in block
    assert "malha-ci-provisioning-receipt/1" not in workflow  # the schema lives in the writer


def test_workflow_cache_is_availability_only_and_pinned_to_the_exact_archive():
    workflow = (ROOT / ".github/workflows/repro.yml").read_text()
    installer = (ROOT / "scripts/install_tesseract5.sh").read_text()
    provisioner = (ROOT / "scripts" / "micromamba_provision.py").read_text()
    assert "Availability only" in workflow
    assert "path: .tools/micromamba/cache" in workflow
    assert workflow.count("continue-on-error: true") == 2
    assert "pinned archive, retry + validated cache fallback" in installer
    assert "archive sha256" in provisioner and "extracted micromamba sha256" in provisioner
