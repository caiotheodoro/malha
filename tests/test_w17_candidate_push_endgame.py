"""Focused checks for the wave-17 candidate-push endgame evidence."""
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
    exactness = blocker["literal_head_push_source_exactness"]
    assert exactness["this_checkout_head_is_candidate"] is False
    assert exactness["this_checkout_head_descends_from_candidate"] is True
    assert exactness["head_command_valid_only_when_reviewed_checkout_head_equals_candidate"] is True
    assert exactness["worker_checkout_head_command_lawful"] is False
    assert blocker["certified_descendant_input_present"] is False


def test_wave22_descendant_non_substitution_is_machine_visible() -> None:
    data = artifact()
    wave22 = data["wave22_reevaluation"]
    assert wave22["wave22_integrated_head"] == "76a3876505b24e3b76c41c9696735d62ab21eb9f"
    assert wave22["wave22_integrated_head_is_descendant_of_candidate"] is True
    assert wave22["wave22_integrated_head_is_ancestor_of_this_worktree"] is True
    assert wave22["wave17_ledger_bytes_equal_candidate_at_wave22"] is True
    assert wave22["candidate_to_wave22_diff"]["commits"] == 173
    assert wave22["candidate_to_wave22_diff"]["file_count"] == 238
    assert wave22["candidate_to_wave22_diff"]["frozen_or_sealed_paths"] == []
    control = wave22["fixedpoint_control_surface_changes"]
    assert control["results_ci_python_files"] is True
    assert control["changed_count"] == 60
    assert "scripts/release_ordering.py" in control["changed_paths"]
    assert "results/ci/final_head_tests.py" in control["changed_paths"]
    assert "scripts/w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "tests/test_w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "Makefile" in control["changed_paths"]
    assert wave22["certified_descendant_input_filename_candidates"] == []
    assert wave22["accepted_as_certified_fixedpoint_descendant_by_this_gate"] is False
    assert wave22["substitutes_for_exact_candidate_push"] is False
    assert wave22["exact_head_green_evidence_transfers_to_wave17_closure"] is False


def test_wave23_descendant_non_substitution_is_machine_visible() -> None:
    data = artifact()
    assert data["schema"] == "malha-w17-candidate-push-endgame/6"
    assert data["decision"] == "D355"
    wave23 = data["wave23_reevaluation"]
    assert wave23["wave23_integrated_head"] == "811a912bd6594648034bf5be738e4c2973ff6bb4"
    assert wave23["wave23_integrated_head_is_descendant_of_candidate"] is True
    assert wave23["wave23_integrated_head_is_ancestor_of_this_worktree"] is True
    assert wave23["wave17_ledger_bytes_equal_candidate_at_wave23"] is True
    assert wave23["candidate_to_wave23_diff"]["commits"] == 201
    assert wave23["candidate_to_wave23_diff"]["merge_commits"] == 39
    assert wave23["candidate_to_wave23_diff"]["file_count"] == 303
    assert wave23["candidate_to_wave23_diff"]["frozen_or_sealed_paths"] == []
    control = wave23["fixedpoint_control_surface_changes"]
    assert control["results_ci_python_files"] is True
    assert control["changed_count"] == 78
    assert "scripts/release_ordering.py" in control["changed_paths"]
    assert "scripts/thirdparty_execution_proof.py" in control["changed_paths"]
    assert "scripts/w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "tests/test_w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "Makefile" in control["changed_paths"]
    assert wave23["certified_descendant_input_filename_candidates"] == []
    assert wave23["accepted_as_certified_fixedpoint_descendant_by_this_gate"] is False
    assert wave23["substitutes_for_exact_candidate_push"] is False
    assert wave23["exact_head_green_evidence_transfers_to_wave17_closure"] is False


def test_wave24_descendant_non_substitution_is_machine_visible() -> None:
    data = artifact()
    wave24 = data["wave24_reevaluation"]
    assert wave24["wave24_integrated_head"] == "b19087098e62f84b787a640edf77c242f09b812b"
    assert wave24["wave24_integrated_head_is_descendant_of_candidate"] is True
    assert wave24["wave24_integrated_head_is_ancestor_of_this_worktree"] is True
    assert wave24["wave17_ledger_bytes_equal_candidate_at_wave24"] is True
    assert wave24["candidate_to_wave24_diff"]["commits"] == 230
    assert wave24["candidate_to_wave24_diff"]["merge_commits"] == 49
    assert wave24["candidate_to_wave24_diff"]["file_count"] == 354
    assert wave24["candidate_to_wave24_diff"]["frozen_or_sealed_paths"] == []
    control = wave24["fixedpoint_control_surface_changes"]
    assert control["results_ci_python_files"] is True
    assert control["changed_count"] == 93
    assert ".github/workflows/repro-pool-container-w24-worker.yml" in control["changed_paths"]
    assert "scripts/thirdparty_execution_proof.py" in control["changed_paths"]
    assert "scripts/w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "tests/test_w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "Makefile" in control["changed_paths"]
    assert wave24["certified_descendant_input_filename_candidates"] == []
    assert wave24["accepted_as_certified_fixedpoint_descendant_by_this_gate"] is False
    assert wave24["substitutes_for_exact_candidate_push"] is False
    assert wave24["exact_head_green_evidence_transfers_to_wave17_closure"] is False


def test_wave25_terminal_green_validation_does_not_substitute_or_transfer() -> None:
    data = artifact()
    wave25 = data["wave25_reevaluation"]
    assert wave25["wave25_integrated_head"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    assert wave25["wave25_integrated_head_is_descendant_of_candidate"] is True
    assert wave25["wave25_integrated_head_is_ancestor_of_this_worktree"] is True
    assert wave25["wave17_ledger_bytes_equal_candidate_at_wave25"] is True
    assert wave25["candidate_to_wave25_diff"]["commits"] == 254
    assert wave25["candidate_to_wave25_diff"]["merge_commits"] == 58
    assert wave25["candidate_to_wave25_diff"]["file_count"] == 401
    assert wave25["candidate_to_wave25_diff"]["frozen_or_sealed_paths"] == []
    control = wave25["fixedpoint_control_surface_changes"]
    assert control["results_ci_python_files"] is True
    assert control["changed_count"] == 108
    assert ".github/workflows/repro-pool-container-w25-exactw24-full.yml" in control["changed_paths"]
    assert "scripts/hosted_validation_w25_trigger_red_evidence.py" in control["changed_paths"]
    assert "scripts/w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "tests/test_w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "Makefile" in control["changed_paths"]
    assert wave25["certified_descendant_input_filename_candidates"] == []
    assert wave25["accepted_as_certified_fixedpoint_descendant_by_this_gate"] is False
    assert wave25["substitutes_for_exact_candidate_push"] is False
    assert wave25["exact_head_green_evidence_transfers_to_wave17_closure"] is False

    green = wave25["terminal_green_validation"]
    assert green["run_id"] == 48049938119
    assert green["integrated_head"] == wave25["wave25_integrated_head"]
    assert green["verdict"] == "green"
    assert green["tests_verdict"] == "green"
    assert green["run_conclusion"] == "success"
    assert green["jobs_not_succeeded"] == []
    assert green["other_runs_of_the_commit_not_green"] == []
    assert green["failing_tests"] == []
    assert green["steps_not_passed"] == []
    assert green["counts_as"]["green_validation_evidence_at_wave25_integrated_head"] is True
    assert green["counts_as"]["wave17_closure_evidence"] is False
    assert green["counts_as"]["fixedpoint_descendant_certification_input"] is False
    assert green["boundary"]["exact_head_green_validation_does_not_transfer_to_wave17_closure"] is True
    tiers = {x["tier"]: x for x in green["tiers"]}
    assert tiers["extended"]["sha256"] == "16eab1f4c393155de18cb437cfc44322831061937b18206739046ff9c97a12f6"
    assert tiers["full"]["sha256"] == "6d463d7bb5d47d695eca85110208177d89ad6e6b5a368b02bab25170d7555f30"
    assert tiers["extended"]["tests"] == {
        "collected": 3228, "passed": 3226, "failed": [], "errors": [], "skipped": 2
    }
    assert tiers["full"]["tests"] == {
        "collected": 3228, "passed": 3228, "failed": [], "errors": [], "skipped": 0
    }
    blocker = data["exact_machine_visible_blocker"]["wave25_terminal_green_validation"]
    assert blocker["verdict"] == "green"
    assert blocker["transfers_to_wave17_closure"] is False
    assert blocker["certifies_fixedpoint_descendant"] is False


def test_wave26_terminal_red_validation_sharpens_blocker_without_transfer() -> None:
    data = artifact()
    wave26 = data["wave26_reevaluation"]
    assert wave26["wave26_integrated_head"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    assert wave26["wave26_integrated_head_is_descendant_of_candidate"] is True
    assert wave26["wave26_integrated_head_is_ancestor_of_this_worktree"] is True
    assert wave26["wave17_ledger_bytes_equal_candidate_at_wave26"] is True
    assert wave26["candidate_to_wave26_diff"]["commits"] == 298
    assert wave26["candidate_to_wave26_diff"]["merge_commits"] == 68
    assert wave26["candidate_to_wave26_diff"]["file_count"] == 476
    assert wave26["candidate_to_wave26_diff"]["frozen_or_sealed_paths"] == []
    control = wave26["fixedpoint_control_surface_changes"]
    assert control["results_ci_python_files"] is True
    assert control["changed_count"] == 126
    assert ".github/workflows/repro-pool-container-w26-exactw25-full.yml" in control["changed_paths"]
    assert "scripts/w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "tests/test_w17_candidate_push_endgame.py" in control["changed_paths"]
    assert "Makefile" in control["changed_paths"]
    assert wave26["certified_descendant_input_filename_candidates"] == []
    assert wave26["accepted_as_certified_fixedpoint_descendant_by_this_gate"] is False
    assert wave26["substitutes_for_exact_candidate_push"] is False
    assert wave26["exact_head_validation_evidence_transfers_to_wave17_closure"] is False

    red = wave26["terminal_red_validation"]
    assert red["run_id"] == 48109241008
    assert red["integrated_head"] == wave26["wave26_integrated_head"]
    assert red["verdict"] == "red"
    assert red["tests_verdict"] == "red"
    assert red["run_conclusion"] == "failure"
    assert red["jobs_not_succeeded"] == ["fresh-clone", "fresh-clone-tex"]
    assert red["missing_receipt_tiers"] == ["extended"]
    assert red["extended_receipt_stored"] is False
    assert red["full_receipt_stored"] is True
    assert red["steps_not_passed"] == ["test"]
    assert len(red["failing_tests"]) == 8
    assert red["counts_as"]["completed_hosted_validation_workflow_run_evidence_at_wave26_integrated_head"] is True
    assert red["counts_as"]["complete_validation_evidence_at_wave26_integrated_head"] is False
    assert red["counts_as"]["green_validation_evidence_at_wave26_integrated_head"] is False
    assert red["counts_as"]["red_or_incomplete_validation_evidence_at_wave26_integrated_head"] is True
    assert red["counts_as"]["wave17_closure_evidence"] is False
    assert red["counts_as"]["fixedpoint_descendant_certification_input"] is False
    assert red["boundary"]["terminal_red_or_incomplete_evidence_is_negative_exact_head_evidence_only"] is True
    assert red["boundary"]["missing_extended_tier_receipt_is_not_passing_evidence"] is True
    tiers = {x["tier"]: x for x in red["tiers"]}
    assert tiers["extended"]["receipt_stored"] is False
    assert tiers["full"]["sha256"] == "af041ecce609d0e25dcfbbec3235e9dbb12f1b93c76161b914e1bb4ca4bfdbbd"
    assert tiers["full"]["artifact_zip_digest"] == (
        "sha256:fa0c86a2dce876bfcc78a4b8244efa582fc44f43c707fb4d734b3e77b5ebaab1"
    )
    assert tiers["full"]["tests"]["collected"] == 3290
    assert tiers["full"]["tests"]["passed"] == 3282
    assert len(tiers["full"]["tests"]["failed"]) == 8
    assert tiers["full"]["tests"]["skipped"] == 0
    blocker = data["exact_machine_visible_blocker"]["wave26_terminal_red_validation"]
    assert blocker["verdict"] == "red"
    assert blocker["tests_verdict"] == "red"
    assert blocker["full_tier_failing_test_count"] == 8
    assert blocker["missing_receipt_tiers"] == ["extended"]
    assert blocker["extended_receipt_stored"] is False
    assert blocker["transfers_to_wave17_closure"] is False
    assert blocker["certifies_fixedpoint_descendant"] is False
    assert blocker["is_positive_validation_evidence"] is False


def test_lawful_action_lattice_leaves_worker_with_evidence_only() -> None:
    lattice = artifact()["lawful_action_lattice"]
    renew = lattice["reobserve_remote_refs_and_regenerate_posthoc_evidence"]
    assert renew["worker_lawful"] is True
    assert renew["performed_in_this_update"] is True
    assert renew["closes_wave17"] is False
    collect = lattice["collect_already_completed_wave26_terminal_validation_evidence"]
    assert collect["worker_lawful"] is True
    assert collect["performed_in_this_update"] is True
    assert collect["reran_validation"] is False
    assert collect["closes_wave17"] is False
    push = lattice["push_fixedpoint_candidate_once_after_manual_integration_review"]
    assert push["worker_lawful"] is False
    assert push["integration_lawful_only_after_manual_review"] is True
    assert push["required_source_commit"] == CANDIDATE
    assert push["required_checkout_head_exactly_source_commit"] is True
    assert lattice["push_this_worker_head_to_wave17"]["lawful"] is False
    assert lattice["resume_fixedpoint"]["lawful_now"] is False
    assert lattice["resume_fixedpoint"]["requires_wave17_ref"] == CANDIDATE
    assert lattice["replace_receipts_or_use_archive_bytes"]["lawful"] is False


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
    assert "Why the wave-22 descendant does not substitute" in text
    assert "Why the wave-23 descendant does not substitute either" in text
    assert "Why the wave-24 descendant does not substitute either" in text
    assert "Why terminal green wave-25 validation still does not substitute" in text
    assert "terminal green exact-head validation evidence for wave 25 only" in text
    assert "Why terminal red/incomplete wave-26 validation sharpens the blocker" in text
    assert "terminal red/incomplete exact-head evidence for wave 26 only" in text
    assert "positive validation evidence for wave 26" in text
    assert "not wave-17 closure evidence" in text
    assert "Lawful action lattice" in text
    assert "changes\n**60** fixed-point control" in text
    assert "candidate-to-wave-23 move changes\n**78**" in text
    assert "candidate-to-wave-24 move changes\n**93**" in text
    assert "candidate-to-wave-25 move changes\n**108**" in text
    assert "candidate-to-wave-26 move changes\n**126**" in text
    assert "missing receipt tiers in this pinned evidence: **extended**" in text
    assert "collect already-completed wave-26 terminal validation evidence: worker lawful **True**" in text
    assert "reran validation **False**" in text
    assert "push this worker head to wave 17: lawful **False**" in text
