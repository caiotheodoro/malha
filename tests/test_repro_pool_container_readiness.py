"""Container-evidence readiness at the wave-17 integration head (D252).

Offline tests: no docker, no Tesseract, no hosted API and no world regeneration.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("repro_pool_container_readiness_t", ROOT / "scripts" / "repro_pool_container_readiness.py")
W17 = R.W17_INTEGRATED_HEAD
W16 = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"


def _report():
    return json.loads(R.OUT_JSON.read_text())


def test_the_committed_readiness_artifacts_are_the_deterministic_rendering():
    assert R.check_files() == []
    report = _report()
    assert report == R.build_report()
    assert R.OUT_MD.read_text() == R.render_md(report)
    assert report["reference"]["commit"] == W17
    assert report["reference"]["label"] == "wave-17 integrated head"


def test_evidence_and_procedure_are_separate_and_no_sample_becomes_full_pool():
    report = _report()
    ev = report["evidence_at_reference"]
    assert ev["exact_reference_sample_local_container"] is False
    assert ev["current_input_sample_local_container"] is True
    assert ev["exact_reference_full_pool_local_container"] is False
    assert ev["current_input_full_pool_hosted_container"] is True
    assert ev["hosted_container_reproduction"] is True
    assert ev["third_party_container_reproduction"] is False

    rows = {Path(r["file"]).name: r for r in ev["matrix"]["rows"]}
    w17 = rows["container_receipt_w17.json"]
    assert w17["git_commit"] == W16
    assert w17["reference_relation"] == "same_inputs_as_reference"
    assert w17["evidence_class"] == "current_input_sample_local_container"
    assert w17["counts_as_full_pool_reproduction"] is False
    assert "full_pool_reproduction" in w17["never_evidence_for"]
    assert "hosted_execution" in w17["never_evidence_for"]
    assert "third_party_execution" in w17["never_evidence_for"]
    w24 = rows["container_receipt_w24_hosted_sample.json"]
    assert w24["runner_kind"] == "github-actions"
    assert w24["reference_relation"] == "same_inputs_as_reference"
    assert w24["evidence_class"] == "current_input_sample_hosted_container"
    assert w24["counts_as_full_pool_reproduction"] is False
    assert "third_party_execution" in w24["never_evidence_for"]
    w24_full = rows["container_receipt_w24_hosted_full.json"]
    assert w24_full["runner_kind"] == "github-actions"
    assert w24_full["reference_relation"] == "same_inputs_as_reference"
    assert w24_full["evidence_class"] == "current_input_full_hosted_container"
    assert w24_full["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in w24_full["never_evidence_for"]
    w25_full = rows["container_receipt_w25_hosted_full.json"]
    assert w25_full["runner_kind"] == "github-actions"
    assert w25_full["reference_relation"] == "same_inputs_as_reference"
    assert w25_full["evidence_class"] == "current_input_full_hosted_container"
    assert w25_full["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in w25_full["never_evidence_for"]
    w26_full = rows["container_receipt_w26_hosted_full.json"]
    assert w26_full["runner_kind"] == "github-actions"
    assert w26_full["reference_relation"] == "same_inputs_as_reference"
    assert w26_full["evidence_class"] == "current_input_full_hosted_container"
    assert w26_full["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in w26_full["never_evidence_for"]
    w27_full = rows["container_receipt_w27_hosted_full.json"]
    assert w27_full["runner_kind"] == "github-actions"
    assert w27_full["reference_relation"] == "inputs_changed_since_receipt"
    assert w27_full["evidence_class"] == "historical_full_hosted_container"
    assert w27_full["counts_as_full_pool_reproduction"] is True
    assert "third_party_execution" in w27_full["never_evidence_for"]

    st = report["status"]
    assert st["local_sample_container_at_reference"] == "current_input_evidence_not_exact"
    assert st["local_full_pool_container"] == "procedure_ready_not_executed"
    assert st["manual_hosted_container"] == "procedure_ready_not_run"
    assert st["tracked_hosted_container_evidence"] == "tracked_evidence_present"
    assert st["current_input_full_pool_hosted_container"] == "current_input_evidence_not_exact"
    assert st["manual_hosted_container_at_wave17_reference_commit"] == (
        "not_ready_reference_harness_predates_hosted_runner_metadata")
    assert st["third_party_container"] == "absent_no_submission_or_independent_attestation"
    assert report["procedure"]["harness"]["reference_commit_harness_version"] == 2
    assert report["procedure"]["harness"]["harness_version"] == 3


def test_the_manual_hosted_workflow_wiring_is_present_but_not_evidence():
    report = _report()
    wf = report["procedure"]["manual_hosted_workflow"]
    assert wf["procedure_status"] == "wired_manual_only"
    assert wf["missing_requirements"] == []
    for key in ("manual_dispatch_only", "exact_commit_input", "checks_out_input_commit",
                "full_pool_confirmation_required", "harness_v3_guard", "receipt_shape_checked",
                "github_runner_metadata_enforced", "no_push_or_pull_request_write"):
        assert wf["requirements"][key] is True, key
    text = (ROOT / wf["path"]).read_text()
    assert "workflow_dispatch:" in text and "actions/upload-artifact@v4" in text
    assert "on:\n  push:" not in text
    assert "docker push" not in "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#"))


def _workflow_run_blocks(text):
    blocks, cur, indent = [], None, 0
    for line in text.splitlines():
        if line.strip() == "run: |":
            indent = len(line) - len(line.lstrip())
            cur = []
            blocks.append(cur)
            continue
        if cur is not None:
            if line.strip() == "" or len(line) - len(line.lstrip()) > indent:
                cur.append(line[indent + 2:] if line.strip() else "")
            else:
                cur = None
    return ["\n".join(block) + "\n" for block in blocks]


def test_the_manual_workflow_shell_blocks_and_python_heredocs_parse(tmp_path):
    text = (ROOT / ".github" / "workflows" / "repro-pool-container.yml").read_text()
    blocks = _workflow_run_blocks(text)
    assert len(blocks) >= 5
    heredocs = 0
    for i, block in enumerate(blocks):
        path = tmp_path / f"block{i}.sh"
        path.write_text(block)
        assert subprocess.run(["bash", "-n", str(path)], capture_output=True, check=False).returncode == 0
        lines = block.splitlines()
        for j, line in enumerate(lines):
            if line == "python3 - <<'PY'":
                body = []
                for x in lines[j + 1:]:
                    if x == "PY":
                        break
                    body.append(x)
                compile("\n".join(body) + "\n", f"block{i}.py", "exec")
                heredocs += 1
    assert heredocs == 2


def test_the_full_pool_scope_is_priced_as_every_committed_world_but_not_run():
    report = _report()
    assert report["procedure"]["harness"]["full_scope_implemented"] is True
    assert report["procedure"]["harness"]["sample_and_full_program_hashes_differ"] is True
    assert report["pool"]["total_worlds_in_selected_slices"] == 270
    assert sum(x["worlds_in_committed_manifest"] for x in report["pool"]["slices"]) == 270
    assert report["status"]["local_full_pool_container"] == "procedure_ready_not_executed"
    md = R.OUT_MD.read_text()
    assert "procedure_ready_not_executed" in md and "not a reproduction receipt" in md
    assert "sample rows never count as full-pool reproduction" in md
    assert "tracked wave-24 GitHub-hosted sample row" in md
    assert "tracked GitHub-hosted full-pool rows" in md
    assert "not exact wave-17 execution or third-party evidence" in md
    assert "independent-operator evidence or arbitrary-machine evidence" in md


def test_semantic_guards_reject_overclaiming():
    report = _report()
    promoted = copy.deepcopy(report)
    row = next(r for r in promoted["evidence_at_reference"]["matrix"]["rows"]
               if r["effective_scope"] == "sample")
    row["counts_as_full_pool_reproduction"] = True
    assert R.semantic_problems(promoted)

    third = copy.deepcopy(report)
    third["evidence_at_reference"]["third_party_container_reproduction"] = True
    assert R.semantic_problems(third)

    both = copy.deepcopy(report)
    both["status"]["local_full_pool_container"] = "procedure_ready_not_executed"
    both["evidence_at_reference"]["exact_reference_full_pool_local_container"] = True
    assert R.semantic_problems(both)

    missing = copy.deepcopy(report)
    missing["procedure"]["manual_hosted_workflow"]["missing_requirements"] = ["exact_commit_input"]
    assert R.semantic_problems(missing)


def test_a_stale_json_or_markdown_is_rejected(tmp_path, monkeypatch):
    report = _report()
    stale = copy.deepcopy(report)
    stale["evidence_at_reference"]["exact_reference_sample_local_container"] = True
    bad_json = tmp_path / "bad.json"
    bad_md = tmp_path / "bad.md"
    bad_json.write_text(json.dumps(stale, indent=1) + "\n")
    bad_md.write_text(R.render_md(stale))
    monkeypatch.setattr(R, "OUT_JSON", bad_json)
    monkeypatch.setattr(R, "OUT_MD", bad_md)
    assert R.check_files()

    good_json = tmp_path / "good.json"
    good_md = tmp_path / "good.md"
    good_json.write_text(R.render_json(report))
    good_md.write_text(R.render_md(report) + "extra\n")
    monkeypatch.setattr(R, "OUT_JSON", good_json)
    monkeypatch.setattr(R, "OUT_MD", good_md)
    assert any("Markdown" in b for b in R.check_files())
