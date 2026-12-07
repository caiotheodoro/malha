"""Focused checks for the wave-17 candidate-push endgame evidence (D292)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "w17_candidate_push_endgame.py"
ARTIFACT = ROOT / "results" / "closure_posthoc" / "w17_candidate_push_endgame.json"
RENDERING = ROOT / "results" / "closure_posthoc" / "w17_candidate_push_endgame.md"
CANDIDATE = "5afbd59db9a6447e36a65735417397c73a844b92"
RED_OPEN_HEAD = "f1caac4fde598019c4f8f1ccfe5b17b289c3f495"
BASE = "12434422b230c4c2fd244ee0775c91ddc9e9e42e"

spec = importlib.util.spec_from_file_location("w17_candidate_push_endgame", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def artifact() -> dict:
    return json.loads(ARTIFACT.read_text())


def test_committed_endgame_evidence_is_current() -> None:
    p = subprocess.run(
        [sys.executable, str(SCRIPT), "check"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert p.returncode == 0, p.stdout + p.stderr
    assert "ok" in p.stdout


def test_machine_visible_blocker_is_exact_and_worker_cannot_push() -> None:
    data = artifact()
    blocker = data["exact_machine_visible_blocker"]
    assert blocker["code"] == "wave17_branch_not_at_fixedpoint_candidate"
    assert blocker["ref"] == "refs/heads/hillclimb/w17-integrated-malha"
    assert blocker["observed_sha"] == RED_OPEN_HEAD
    assert blocker["required_sha_for_fixedpoint_resume"] == CANDIDATE
    assert blocker["sha_match"] is False
    assert blocker["worker_executable_next_step"] == "none_evidence_only"
    assert blocker["blocking_command_not_run"].startswith("git push origin HEAD:")
    assert data["boundary"]["pushes_wave17_branch"] is False
    assert data["boundary"]["closes_wave17"] is False
    assert data["inputs"]["d285_admission"]["current_by_owning_script"] is True


def test_candidate_move_and_rollback_layers_are_machine_priced() -> None:
    data = artifact()
    push = data["facts"]["candidate_push_if_performed"]
    assert push["fast_forward_from_red_open_head"] is True
    assert push["commits_added_to_tip_view"] == 121
    assert push["files_whose_tip_bytes_change"] == 157
    assert push["inherited_wave18_wave19_integration_segment"]["commits"] == 105
    assert push["candidate_closure_tail_segment"]["commits"] == 16
    assert push["candidate_closure_tail_segment"]["file_count"] == 26
    assert push["segment_file_path_overlap"]["count"] == 25
    assert push["segment_file_path_overlap"]["union_equals_full_move"] is True
    assert push["frozen_or_sealed_paths_in_full_move"] == []
    assert push["receipts_closed_rows_at_candidate"] == 0
    basis = data["facts"]["frozen_or_sealed_path_basis"]
    assert basis["source"] == "scripts/release_gate.py FROZEN_PATHS and SEALED_PATHS"
    assert "src" in basis["frozen_paths"]
    assert "results/v22/episodes_v22.jsonl" in basis["sealed_paths"]
    assert "results/v2/episodes_v21.jsonl" in basis["sealed_paths"]

    rollback = {x["label"]: x for x in data["hypothetical_rollback_consequences"]}
    assert rollback["pre_candidate_red_open_head"]["target"] == RED_OPEN_HEAD
    assert rollback["repaired_wave19_base_before_closure_tail"]["target"] == BASE
    for row in rollback.values():
        assert row["worker_may_perform"] is False
        assert row["hypothetical_reset_consequence"]["ledger_rows_removed_from_tip_view"] == 5
        assert row["hypothetical_reset_consequence"]["interrupted_rows_removed_from_tip_view"] == 1
        assert row["hypothetical_reset_consequence"]["refused_rows_removed_from_tip_view"] == 1
        assert row["hypothetical_reset_consequence"]["frozen_or_sealed_paths_that_would_move"] == []


def test_wave13_and_wave16_archive_bytes_are_not_current_byte_evidence() -> None:
    data = artifact()
    rows = data["facts"]["slot_archive_bytes_at_candidate"]
    assert rows
    assert all(x["bytes_are_wave16_archive_copy"] for x in rows)
    assert not any(x["bytes_are_wave13_archive_copy"] for x in rows)
    assert not any(x["may_be_used_as_wave17_current_byte_evidence"] for x in rows)
    assert data["boundary"]["uses_wave13_or_wave16_archive_bytes_as_current_byte_evidence"] is False


def test_rendering_keeps_blocker_overlap_and_negative_evidence_visible() -> None:
    text = RENDERING.read_text()
    assert "wave17_branch_not_at_fixedpoint_candidate" in text
    assert "worker-executable next step: **`none_evidence_only`**" in text
    assert "segments overlap in **25** file paths" in text
    assert "`receipts_closed` rows at the candidate remain **0**" in text
    assert "may be wave-17 current-byte evidence" in text
    assert "| `results/ci/validation_receipt.json` | True | False | False |" in text
    assert "not a close, not validation, not a push, not a rollback" in text
