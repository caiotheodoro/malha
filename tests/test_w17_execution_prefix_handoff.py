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
CANDIDATE = "175184548f24ce2d6c20fd2497a0d37478bc0ae4"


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
    assert ledger["last_row"]["event"] == "walk_open"
    assert all(x["bytes_unchanged_at_candidate"] for x in data["facts"]["red_evidence_files"])
    assert all(x["bytes_are_wave16_archive_copy"] for x in data["facts"]["slot_files"])
    assert data["boundary"]["worker_replaced_a_receipt"] is False
    assert data["boundary"]["worker_verified_closure"] is False


def test_handoff_separates_the_candidate_from_the_worker_tip() -> None:
    text = RENDERING.read_text()
    assert "worker branch head after the handoff commit is **not** a closure candidate" in text
    assert "use the named candidate commit, not merely the tip of the worker branch" in text
    assert "git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha" in text
    assert "no exact-head validation run, hosted tail observation, closure verification or close" in text
