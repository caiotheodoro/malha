"""Focused checks for the wave-17 closure execution-resume admission artifact (D285)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "w17_closure_resume_admission.py"
ARTIFACT = ROOT / "results" / "closure_posthoc" / "w17_execution_resume_admission.json"
RENDERING = ROOT / "results" / "closure_posthoc" / "w17_execution_resume_admission.md"
OBSERVATION = ROOT / "results" / "closure_posthoc" / "w17_execution_resume_remote_observation.json"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
SUPERSEDED = "175184548f24ce2d6c20fd2497a0d37478bc0ae4"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"

spec = importlib.util.spec_from_file_location("w17_resume_admission", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_committed_admission_is_current() -> None:
    p = subprocess.run(
        [sys.executable, str(SCRIPT), "check"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ok" in p.stdout


def test_admission_preserves_failure_rows_and_candidate_lineage() -> None:
    data = json.loads(ARTIFACT.read_text())
    commits = data["facts"]["commits"]
    ledger = data["facts"]["ledger"]
    assert data["candidate_commit"] == CANDIDATE
    assert data["superseded_probe_commit"] == SUPERSEDED
    assert commits["candidate_is_ancestor_of_pinned_w20_worker_head"] is True
    assert commits["red_open_head_is_ancestor_of_candidate"] is True
    assert commits["superseded_probe_is_ancestor_of_candidate"] is True
    assert commits["candidate_is_ancestor_of_superseded_probe"] is False
    assert ledger["rows"] == 11
    assert ledger["step_failed_rows"] == 1
    assert ledger["interrupted_rows"] == 1
    assert ledger["refused_rows"] == 3
    assert ledger["receipts_closed_rows"] == 0
    assert ledger["last_row"]["event"] == "call_stopped"
    assert all(x["bytes_are_wave16_archive_copy"] for x in data["facts"]["slot_files_at_candidate"])
    assert not any(data["facts"]["closing_files_at_candidate"].values())


def test_pinned_remote_observation_blocks_before_first_candidate_push() -> None:
    data = json.loads(ARTIFACT.read_text())
    obs = json.loads(OBSERVATION.read_text())
    ref = "refs/heads/hillclimb/w17-integrated-malha"
    assert obs["refs"][ref]["sha"] == RED_OPEN_HEAD
    assert data["facts"]["remote_refs"]["wave_branch_sha"] == RED_OPEN_HEAD
    assert data["facts"]["remote_refs"]["wave_branch_state"] == "red_open_head_still_advertised"
    assert data["admission"]["resume_now"] is False
    assert data["admission"]["verdict"] == "blocked_before_first_candidate_push"
    assert data["admission"]["first_unheld_precondition"] == "wave17_branch_at_fixedpoint_candidate"
    downstream = data["facts"]["downstream_closure_completion_evidence"]
    assert downstream["wave17_receipts_in_slot_at_candidate"]["status"] == "absent"
    assert downstream["green_hosted_final_head_evidence_for_w17"]["status"] == "absent"
    assert downstream["red_hosted_final_head_evidence_for_w17"]["status"] == "present_as_failure_evidence"
    assert downstream["closure_verification"]["status"] == "not_run"
    assert data["boundary"]["pushes_wave17_branch"] is False
    assert data["boundary"]["runs_closure_verify"] is False


def test_remote_observation_hash_binding_is_checked(tmp_path, monkeypatch) -> None:
    data = json.loads(OBSERVATION.read_text())
    ref = "refs/heads/hillclimb/w17-integrated-malha"
    data["refs"][ref]["sha"] = "0" * 40
    mutated = tmp_path / "observation.json"
    mutated.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    monkeypatch.setattr(mod, "OBS_PATH", mutated)
    _got, problems = mod.load_observation()
    assert any("line hash" in p or "stdout hash" in p for p in problems)


def test_rendering_keeps_red_evidence_and_no_closure_claim_visible() -> None:
    text = RENDERING.read_text()
    assert "blocked_before_first_candidate_push" in text
    assert "red_open_head_still_advertised" in text
    assert "interrupted rows **1**" in text
    assert "`receipts_closed` rows: **0**" in text
    assert "exact-head validation is owed at the later tail step" in text
    assert "stored red wave-17 hosted evidence remains failure evidence" in text
    assert "not a close, not validation and not permission" in text
