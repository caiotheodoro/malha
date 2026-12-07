"""Focused checks for the release-CI open-layer dependency model (D292)."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "results" / "ci" / "release_ci_openlayer_model.py"
MODEL_PATH = ROOT / "results" / "ci" / "release_ci_openlayer" / "MODEL.json"
README_PATH = ROOT / "results" / "ci" / "release_ci_openlayer" / "README.md"

spec = importlib.util.spec_from_file_location("release_ci_openlayer_model", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
ro, cf = mod.ro, mod.cf

MODEL = json.loads(MODEL_PATH.read_text())
W17 = json.loads((ROOT / mod.W17_ADMISSION).read_text())


def test_committed_model_is_the_current_rendering_and_valid() -> None:
    built = mod.build_model()
    assert mod.model_problems(built) == []
    assert json.loads(MODEL_PATH.read_text()) == built
    assert README_PATH.read_text() == mod.render(built)
    p = subprocess.run([sys.executable, str(SCRIPT), "check"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr


def test_model_is_fixedpoint_safe_and_derives_the_owning_orders() -> None:
    assert MODEL["depends_on_head"] is False
    assert "head" not in MODEL
    assert "content_tree_sha256" not in MODEL
    assert MODEL["release_order"]["authority_command"] == "make release-order"
    assert [r["name"] for r in MODEL["release_order"]["layers"]] == list(ro.LAYER_NAMES)
    assert MODEL["dependency_model"]["fixedpoint_execution_order"] == list(cf.ORDER)
    assert MODEL["release_order"]["preflight_and_cross_gzip_may_be_swapped"] is True
    assert MODEL["one_slot_contract"]["open_wave"] == "w17"


def test_wave17_evidence_is_pinned_and_not_a_wave21_or_validation_claim() -> None:
    ev = MODEL["wave17_evidence"]
    assert ev["admission"] == W17["admission"]
    assert ev["admission"]["verdict"] == "blocked_before_first_candidate_push"
    assert ev["admission"]["resume_now"] is False
    assert ev["admission"]["first_unheld_precondition"] == "wave17_branch_at_fixedpoint_candidate"
    assert ev["receipts_closed_rows"] == W17["facts"]["ledger"]["receipts_closed_rows"]
    assert all(row["bytes_are_wave16_archive_copy"] for row in ev["slot_files_at_candidate"])
    downstream = ev["downstream_closure_completion_evidence"]
    assert downstream["wave17_receipts_in_slot_at_candidate"]["status"] == "absent"
    assert downstream["red_hosted_final_head_evidence_for_w17"]["status"] == "present_as_failure_evidence"
    assert downstream["closure_verification"]["status"] == "not_run"


def test_claim_boundaries_keep_exact_evidence_open_layer_and_wave_closure_distinct() -> None:
    wave21 = MODEL["claim_boundaries"]["wave21_closure_claim"]
    assert wave21["currently_supported"] is False
    assert "closing_record.py registry entry for w21" in wave21["missing"]
    assert "wave17 closure" in wave21["not_implied_by"]
    assert "release_order closed" in wave21["not_implied_by"]
    release = MODEL["claim_boundaries"]["release_order_closed_claim"]
    assert release["currently_asserted_by_this_model"] is False
    assert "exact-head stored evidence alone" in release["not_satisfied_by"]
    moves = {m["id"]: m for m in MODEL["lawful_integration_moves"]}
    assert moves["leave_ci_layer_open_and_report_it"]["status"] == "lawful_now"
    assert moves["collect_exact_head_validation_without_slot_transfer"]["status"] == "lawful_evidence_advancement"
    assert moves["resume_wave17_fixedpoint_closure"]["status"] == "blocked_now"
    assert moves["transfer_active_slot"]["status"] == "not_lawful_now"
    assert moves["claim_wave21_wave_closure"]["status"] == "forbidden_in_this_tree"
    assert "slot_overwrite_guard" in moves["transfer_active_slot"]["preconditions_all"]
    assert "wave17_fixedpoint_admission" in moves["transfer_active_slot"]["preconditions_all"]
    assert "historical_slot_bytes_preserved" in moves["transfer_active_slot"]["slot_overwrite_guard_any_of"]
    assert "current_run_slot_bytes" in moves["transfer_active_slot"]["slot_overwrite_guard_any_of"]


def test_negative_control_removing_the_preservation_precondition_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"] = [
        e for e in mutated["dependency_model"]["edges"] if e["id"] != "e_preserve_satisfies_overwrite_guard"
    ]
    assert any("missing required edge historical_slot_bytes_preserved->slot_overwrite_guard" in p
               for p in mod.model_problems(mutated))


def test_negative_control_permitting_wave21_closure_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["claim_boundaries"]["wave21_closure_claim"]["currently_supported"] = True
    assert any("wave-21 closure claim is not forbidden" in p for p in mod.model_problems(mutated))


def test_negative_control_substituting_wave17_for_wave21_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["non_substitution_rules"] = [
        r for r in mutated["non_substitution_rules"]
        if r["id"] != "wave17_closure_is_not_wave21_closure"
    ]
    assert any("wave17_closure_is_not_wave21_closure" in p for p in mod.model_problems(mutated))


def test_negative_control_a_hard_dependency_cycle_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"].append(
        mod.edge("control_cycle", "release_order_closed_claim", "source_tree_committed",
                 "execution_order", "negative control", "D292")
    )
    assert any("cycle" in p for p in mod.model_problems(mutated))


def test_action_evaluator_requires_preservation_and_wave17_admission_for_slot_transfer() -> None:
    status = {"verdict": "open", "next_step": "ci", "source_paths_changed_since": [],
              "layers": [{"layer": "ci", "holds": False, "problems": ["moved"]}]}
    preserved = [{"path": path, "present": True, "archive_matches": ["results/ci/w16/x"]}
                 for path in mod.SLOT_FILES]
    evaluation = mod.evaluate_actions(status, preserved, W17)
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert evaluation["historical_slot_bytes_preserved_elsewhere"] is True
    assert evaluation["active_slot_contains_an_only_copy"] is False
    assert actions["collect_exact_head_validation_without_slot_transfer"]["lawful"] is True
    assert actions["transfer_active_slot"]["lawful"] is False
    assert actions["resume_wave17_fixedpoint_closure"]["lawful"] is False
    assert actions["claim_wave21_wave_closure"]["lawful"] is False

    admitted = copy.deepcopy(W17)
    admitted["admission"]["resume_now"] = True
    evaluation = mod.evaluate_actions(status, preserved, admitted)
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert actions["transfer_active_slot"]["lawful"] is True

    unpreserved = copy.deepcopy(preserved)
    unpreserved[0]["archive_matches"] = []
    evaluation = mod.evaluate_actions(status, unpreserved, admitted)
    assert evaluation["active_slot_contains_an_only_copy"] is True
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert actions["transfer_active_slot"]["lawful"] is False


def test_overwrite_guard_also_accepts_bytes_of_the_current_closing_run() -> None:
    rows = []
    for path in mod.SLOT_FILES:
        row = {"path": path, "present": True, "archive_matches": []}
        if path in mod.RECEIPT_FILES:
            row["names_current_content"] = True
        rows.append(row)
    guard = mod.slot_overwrite_guard_state(rows)
    assert guard["holds"] is True
    assert guard["any_current_receipt"] is True
    assert all(row["overwrite_permitted_by_guard"] for row in guard["rows"])

    broken = [dict(row) for row in rows]
    for row in broken:
        if row["path"] in mod.RECEIPT_FILES:
            row["names_current_content"] = False
    guard = mod.slot_overwrite_guard_state(broken)
    assert guard["holds"] is False


def test_probe_is_machine_readable_and_separates_live_state_from_committed_model() -> None:
    before = MODEL_PATH.read_bytes(), README_PATH.read_bytes()
    p = subprocess.run([sys.executable, str(SCRIPT), "probe"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    live = json.loads(p.stdout)
    assert live["schema"] == mod.PROBE_SCHEMA
    assert live["depends_on_head"] is True
    assert live["open_wave"] == "w17"
    assert len(live["slot_files"]) == len(mod.SLOT_FILES)
    assert all(row["present"] for row in live["slot_files"])
    assert all(row["archive_matches"] for row in live["slot_files"])
    evaluation = live["evaluation"]
    assert evaluation["historical_slot_bytes_preserved_elsewhere"] is True
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert actions["transfer_slot_for_a_later_wave"]["lawful"] is False
    assert actions["claim_wave21_wave_closure"]["lawful"] is False
    assert "copying archived receipt bytes forward as current evidence" in evaluation["forbidden_regardless"]
    assert (MODEL_PATH.read_bytes(), README_PATH.read_bytes()) == before
