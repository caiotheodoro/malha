"""Focused checks for the wave-17 execution-prefix handoff artifact (D270)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "w17_execution_prefix_handoff.py"
ARTIFACT = ROOT / "results" / "closure_posthoc" / "w17_execution_prefix_handoff.json"
RENDERING = ROOT / "results" / "closure_posthoc" / "w17_execution_prefix_handoff.md"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"


def test_committed_handoff_is_current() -> None:
    p = subprocess.run(
        [sys.executable, str(SCRIPT), "check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ok" in p.stdout


def test_handoff_preserves_red_rows_and_does_not_replace_receipts() -> None:
    data = json.loads(ARTIFACT.read_text())
    ledger = data["facts"]["ledger"]
    assert data["candidate_commit"] == CANDIDATE
    assert ledger["base_is_byte_prefix_of_candidate"] is True
    assert ledger["receipts_closed_rows"] == 0
    assert ledger["last_row"]["event"] == "call_stopped"
    assert ledger["last_row"]["kind"] == "refused"
    assert ledger["last_row"]["step"] == "index"
    assert ledger["candidate_rows"] == ledger["base_rows"] + 5
    assert all(x["bytes_unchanged_at_candidate"] for x in data["facts"]["red_evidence_files"])
    assert all(x["bytes_are_wave16_archive_copy"] for x in data["facts"]["slot_files"])
    assert data["boundary"]["worker_replaced_a_receipt"] is False
    assert data["boundary"]["worker_verified_closure"] is False
    assert data["facts"]["fixedpoint_log"]["blocked_at"] == "pushed"
    assert "offline_proof" in data["facts"]["fixedpoint_log"]["done_steps_in_final_state"]


def test_handoff_separates_the_candidate_from_the_worker_tip() -> None:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", CANDIDATE, "HEAD"], cwd=ROOT, check=False
    ).returncode
    assert head != CANDIDATE
    assert ancestor == 0
    text = RENDERING.read_text()
    assert "worker branch head after the handoff commit is **not** a closure candidate" in text
    assert "use the named candidate commit, not merely the tip of the worker branch" in text
    assert "git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha" in text
    assert "no exact-head validation run, hosted tail observation, closure verification or close" in text
