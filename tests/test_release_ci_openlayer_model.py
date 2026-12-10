"""Focused checks for the release-CI open-layer dependency model (D295, repaired in D305)."""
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


def test_negative_control_tracked_export_cannot_be_a_gate_or_slot_substitute() -> None:
    sem = MODEL["exact_head_evidence_semantics"]["tracked_export_store"]
    assert sem["gate_effect"].startswith("none:")
    assert "active slot receipts" in sem["may_not_substitute_for"]
    assert "validation of any descendant head" in sem["may_not_substitute_for"]
    assert "red" in sem["red_row_semantics"] and "failure evidence" in sem["red_row_semantics"]

    mutated = copy.deepcopy(MODEL)
    mutated["exact_head_evidence_semantics"]["tracked_export_store"]["gate_effect"] = (
        "may satisfy the final-head gate")
    assert any("not barred from gate-input effect" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["exact_head_evidence_semantics"]["tracked_export_store"]["may_not_substitute_for"] = []
    assert any("not barred from slot substitution" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["non_substitution_rules"] = [
        r for r in mutated["non_substitution_rules"]
        if r["id"] != "tracked_exact_head_export_is_not_a_gate_row"
    ]
    assert any("tracked_exact_head_export_is_not_a_gate_row" in p
               for p in mod.model_problems(mutated))


def test_negative_control_removing_exact_scope_separation_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"] = [
        e for e in mutated["dependency_model"]["edges"]
        if e["id"] != "e_integration_exact_evidence_not_wave17_tail"
    ]
    assert any("integration_exact_head_validation_evidence->wave17_fixedpoint_complete" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["exact_head_evidence_semantics"]["transfer_rule"] = "exact rows transfer when green"
    assert any("exact-head non-transfer rule" in p for p in mod.model_problems(mutated))


def test_negative_control_a_probe_cannot_authorize_slot_transfer() -> None:
    mutated = copy.deepcopy(MODEL)
    moves = {m["id"]: m for m in mutated["lawful_integration_moves"]}
    moves["transfer_active_slot"]["probe_can_authorize"] = True
    assert any("probe is allowed to authorize slot transfer" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    moves = {m["id"]: m for m in mutated["lawful_integration_moves"]}
    moves["transfer_active_slot"]["preconditions_all"] = [
        x for x in moves["transfer_active_slot"]["preconditions_all"]
        if x != "owning fixed-point slot step"
    ]
    assert any("slot transfer lacks precondition owning fixed-point slot step" in p
               for p in mod.model_problems(mutated))


def test_negative_control_a_hard_dependency_cycle_is_invalid() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"].append(
        mod.edge("control_cycle", "release_order_closed_claim", "source_tree_committed",
                 "execution_order", "negative control", "D295")
    )
    assert any("cycle" in p for p in mod.model_problems(mutated))


def test_action_evaluator_requires_guard_admission_and_owning_step_for_slot_transfer() -> None:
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
    assert actions["transfer_active_slot"]["lawful"] is False
    assert actions["transfer_active_slot"]["preservation_and_admission_visible"] is True
    assert "owning fixed-point slot step" in actions["transfer_active_slot"]["missing_preconditions"]

    in_step = mod.evaluate_actions(status, preserved, admitted,
                                   {"owning_slot_step_active": True})
    in_step_actions = {a["action"]: a for a in in_step["actions"]}
    assert in_step_actions["transfer_active_slot"]["lawful"] is True

    unpreserved = copy.deepcopy(preserved)
    unpreserved[0]["archive_matches"] = []
    evaluation = mod.evaluate_actions(status, unpreserved, admitted)
    assert evaluation["active_slot_contains_an_only_copy"] is True
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert actions["transfer_active_slot"]["lawful"] is False


def test_exact_head_advancement_is_parallel_even_when_ci_is_not_the_open_layer() -> None:
    preserved = [{"path": path, "present": True, "archive_matches": ["results/ci/w16/x"]}
                 for path in mod.SLOT_FILES]
    status = {"verdict": "open", "next_step": "make paper-preflight",
              "source_paths_changed_since": [],
              "layers": [{"layer": "preflight", "holds": False, "problems": ["stale"]},
                         {"layer": "ci", "holds": True, "problems": []}]}
    actions = {a["action"]: a for a in mod.evaluate_actions(status, preserved, W17)["actions"]}
    assert actions["leave_ci_layer_open_and_report_it"]["lawful"] is False
    assert actions["collect_exact_head_validation_without_slot_transfer"]["lawful"] is True
    assert actions["collect_exact_head_validation_without_slot_transfer"]["advances_slot_receipt_credit"] is False

    status = {"verdict": "stale", "next_step": "make release-refresh",
              "source_paths_changed_since": ["docs/x.md"],
              "layers": [{"layer": "index", "holds": True, "problems": []},
                         {"layer": "ci", "holds": True, "problems": []}]}
    evaluation = mod.evaluate_actions(status, preserved, W17)
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert evaluation["freshness_advancement"]["state"] == "stale_source_restart_at_index"
    assert actions["integrate_source_and_restart_release_order"]["lawful"] is True
    assert actions["collect_exact_head_validation_without_slot_transfer"]["lawful"] is True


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


def test_exact_head_rows_are_scoped_to_their_commit_tree_and_context() -> None:
    head = mod.git("rev-parse", "HEAD")
    tree = mod.git("rev-parse", "HEAD^{tree}")
    row = {"source": "local", "full": True, "verdict": "green", "commit": head,
           "tree": tree, "finished_utc": "test-fixture"}
    scoped = mod.exact_row_scope(row, 0, head, tree)
    assert scoped["exactly_current_head_and_tree"] is True
    assert scoped["portability"] == "machine-local self-reported row"
    assert scoped["active_slot_write_effect"] == "none"
    assert scoped["release_order_closure_credit"] == "none_by_itself"
    assert scoped["wave17_tail_credit"] == "not_established_by_row_alone"
    assert "owning admitted wave17 fixed-point tail context" in scoped["wave17_tail_credit_requires"]

    other = mod.exact_row_scope(row, 0, "0" * 40, "0" * 40)
    assert other["exactly_current_head_and_tree"] is False

    hosted = dict(row, source="hosted", run_id=123)
    scoped = mod.exact_row_scope(hosted, 0, head, tree)
    assert scoped["portability"] == "hosted row naming a run that can be read again"


def test_exact_head_probe_refuses_malformed_rows_and_reports_absence(monkeypatch) -> None:
    head = mod.git("rev-parse", "HEAD")
    tree = mod.git("rev-parse", "HEAD^{tree}")

    def malformed(_commit, _repo):
        raise ValueError("cut row")

    monkeypatch.setattr(mod.fht, "rows_of", malformed)
    out = mod.exact_head_evidence_probe(head, tree)
    assert out["state"] == "malformed_row_file_refused"
    assert out["latest_full_row"] is None
    assert "no earlier row speaks" in out["collection_effect"]

    monkeypatch.setattr(mod.fht, "rows_of", lambda _commit, _repo: [])
    out = mod.exact_head_evidence_probe(head, tree)
    assert out["state"] == "absent"
    assert out["green_exact_head_evidence_present"] is False
    assert out["slot_transfer_effect"] == "none"


def test_receipt_credit_is_five_axis_and_not_overwrite_permission() -> None:
    sem = MODEL["receipt_slot_credit_semantics"]
    assert sem["credit_requires_all"] == [
        "content_fresh_for_current_contents",
        "green_clean_complete_for_its_recorded_run",
        "open_wave_provenance",
        "run_not_before_last_archive",
        "not_byte_identical_to_stored_evidence",
    ]
    assert sem["overwrite_guard_is_separate"] is True
    assert sem["exact_head_rows_do_not_write_or_satisfy_a_slot"] is True
    row = {"path": mod.RECEIPT_FILES[0], "present": True, "archive_matches": ["results/ci/w16/x"],
           "names_current_content": False,
           "receipt_status": {"red_or_incomplete": False,
                              "provenance_status": "moved_archived_receipt",
                              "run_before_last_archive": True,
                              "codes": ["byte_identical_to_stored_receipt", "run_before_last_archive"]}}
    out = mod.slot_open_layer_semantics(row)
    assert out["slot_layer_credit"] is False
    assert set(out["uncredited_axes"]) == {
        "content_fresh_for_current_contents", "open_wave_provenance",
        "run_not_before_last_archive", "not_byte_identical_to_stored_evidence",
    }
    assert out["axes"]["green_clean_complete_for_its_recorded_run"] is True
    assert out["exact_head_row_may_substitute"] is False


def test_freshness_advancement_distinguishes_stale_source_from_open_ci_layer() -> None:
    layers = [{"layer": "index", "holds": True}, {"layer": "ci", "holds": False}]
    stale = mod.release_freshness_advancement({
        "verdict": "stale", "next_step": "make release-refresh",
        "source_paths_changed_since": ["docs/x.md"], "layers": layers})
    assert stale["state"] == "stale_source_restart_at_index"
    assert stale["advancement_blocker"] == {"kind": "source_freshness", "layer": "index"}
    assert stale["first_unheld_layer"] == "ci"
    assert stale["ci_layer_reading_when_source_stale"] == "diagnostic_only_not_next_closure_step"
    parallel = stale["exact_head_parallel_advancement"]
    assert parallel["lawful_as_scoped_evidence_when_release_order_not_closed"] is True
    assert parallel["refreshes_source_or_index"] is False
    assert parallel["writes_or_credits_slot_receipts"] is False
    assert parallel["closes_release_order_or_any_wave"] is False

    open_ci = mod.release_freshness_advancement({
        "verdict": "open", "next_step": "make ci-receipt CI_TIER=full && make ci-fetch",
        "source_paths_changed_since": [], "layers": layers})
    assert open_ci["state"] == "open_at_ci"
    assert open_ci["advancement_blocker"] == {"kind": "layer", "layer": "ci"}
    assert open_ci["ci_layer_reading_when_source_stale"] == "not_applicable"


def test_freshness_advancement_semantics_are_machine_required_and_cannot_be_weakened() -> None:
    sem = MODEL["open_layer_freshness_advancement_semantics"]
    assert "never an independent release verdict" in sem["status_derivation"]
    assert "restarts at the index" in sem["verdict_readings"]["stale"]
    assert "first unheld layer" in sem["verdict_readings"]["open"]
    parallel = sem["exact_head_parallel_advancement"]
    assert parallel == {
        "lawful_as_scoped_evidence_when_release_order_not_closed": True,
        "requires_slot_transfer": False,
        "refreshes_source_or_index": False,
        "writes_or_credits_slot_receipts": False,
        "closes_release_order_or_any_wave": False,
    }
    assert any("red exact-head rows remain visible failure evidence" in r
               for r in sem["advancement_rules"])

    mutated = copy.deepcopy(MODEL)
    mutated["open_layer_freshness_advancement_semantics"]["exact_head_parallel_advancement"][
        "writes_or_credits_slot_receipts"] = True
    assert any("write or credit slot receipts" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"] = [
        e for e in mutated["dependency_model"]["edges"]
        if e["id"] != "e_integration_exact_evidence_not_source_refresh"
    ]
    assert any("integration_exact_head_validation_evidence->release_index_current" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["non_substitution_rules"] = [
        r for r in mutated["non_substitution_rules"]
        if r["id"] != "exact_head_evidence_does_not_refresh_release_order_source_or_slots"
    ]
    assert any("exact_head_evidence_does_not_refresh_release_order_source_or_slots" in p
               for p in mod.model_problems(mutated))


def test_terminal_green_binding_is_fixed_exact_evidence_with_no_slot_or_closure_effect() -> None:
    binding = json.loads((ROOT / mod.TERMINAL_GREEN_BINDING).read_text())
    terminal = MODEL["terminal_green_exact_head_evidence"]
    assert terminal["artifact_sha256"] == mod.sha256((ROOT / mod.TERMINAL_GREEN_BINDING).read_bytes())
    assert terminal["run_id"] == binding["run"]["id"] == 48049938119
    assert terminal["subject_commit"] == binding["run"]["commit"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    assert terminal["verdict"] == terminal["tests_verdict"] == "green"
    assert terminal["content_tree_sha256_at_subject_commit"] == binding["content_tree_sha256_at_subject_commit"]
    assert terminal["active_slot_write_effect"] == terminal["active_slot_credit_effect"] == "none"
    assert terminal["release_order_closure_effect"] == "none_by_itself"
    assert terminal["wave_closure_effect"] == "none"
    assert terminal["source_or_index_refresh_effect"] == "none"
    assert len(terminal["slot_receipt_credit_still_requires_all"]) == 5
    assert terminal["binding_counts_as"]["active_slot_receipt"] is False
    assert terminal["binding_counts_as"]["release_order_closure"] is False
    assert terminal["binding_receipt_openlayer_diagnosis"][
        "active_receipt_slots_credited_by_this_evidence"] is False
    edges = {(e["id"], e["from"], e["to"], e["type"]) for e in MODEL["dependency_model"]["edges"]}
    assert ("e_terminal_green_exact_evidence_not_slot_credit",
            "terminal_green_integration_exact_head_validation_evidence",
            "ci_receipts_current", "evidence_input_not_sufficient") in edges
    assert ("e_terminal_green_exact_evidence_not_closure",
            "terminal_green_integration_exact_head_validation_evidence",
            "release_order_closed_claim", "evidence_input_not_sufficient") in edges
    rules = {r["id"] for r in MODEL["non_substitution_rules"]}
    assert "terminal_green_exact_head_evidence_is_scoped_not_slot_or_closure" in rules


def test_negative_control_terminal_green_cannot_gain_transfer_or_closure_effect() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["terminal_green_exact_head_evidence"]["active_slot_credit_effect"] = "credits_ci_layer"
    assert any("terminal-green exact-head evidence is allowed slot effect" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_green_exact_head_evidence"]["release_order_closure_effect"] = "closes_release_order"
    assert any("allowed release-order closure effect" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_green_exact_head_evidence"]["binding_counts_as"]["release_order_closure"] = True
    assert any("forbidden evidence through release_order_closure" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_green_exact_head_evidence"]["binding_receipt_openlayer_diagnosis"][
        "active_receipt_slots_credited_by_this_evidence"] = True
    assert any("permits forbidden effect active_receipt_slots_credited_by_this_evidence" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"] = [
        e for e in mutated["dependency_model"]["edges"]
        if e["id"] != "e_terminal_green_exact_evidence_not_slot_credit"
    ]
    assert any("terminal_green_integration_exact_head_validation_evidence->ci_receipts_current" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["non_substitution_rules"] = [
        r for r in mutated["non_substitution_rules"]
        if r["id"] != "terminal_green_exact_head_evidence_is_scoped_not_slot_or_closure"
    ]
    assert any("terminal_green_exact_head_evidence_is_scoped_not_slot_or_closure" in p
               for p in mod.model_problems(mutated))


def test_terminal_red_binding_is_fixed_exact_failure_evidence_with_no_slot_or_closure_effect() -> None:
    binding = json.loads((ROOT / mod.TERMINAL_RED_BINDING).read_text())
    terminal = MODEL["terminal_red_exact_head_evidence"]
    assert terminal["artifact_sha256"] == mod.sha256((ROOT / mod.TERMINAL_RED_BINDING).read_bytes())
    assert terminal["run_id"] == binding["run"]["id"] == 48109241008
    assert terminal["subject_commit"] == binding["run"]["commit"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    assert terminal["verdict"] == terminal["tests_verdict"] == "red"
    assert terminal["failing_test_count"] == len(binding["failing_tests"]) == 8
    assert terminal["content_tree_sha256_at_subject_commit"] == binding["content_tree_sha256_at_subject_commit"]
    assert terminal["full_receipt_stored"] is True
    assert terminal["extended_receipt_stored"] is False
    assert terminal["extended_tier_project_validation_evidence_present"] is False
    assert terminal["active_slot_write_effect"] == terminal["active_slot_credit_effect"] == "none"
    assert terminal["release_order_closure_effect"] == "none_by_itself"
    assert terminal["wave_closure_effect"] == "none"
    assert terminal["source_or_index_refresh_effect"] == "none"
    assert terminal["green_exact_head_validation_would_not_transfer_slots_or_close_a_wave"] is True
    assert len(terminal["slot_receipt_credit_still_requires_all"]) == 5
    assert terminal["binding_counts_as"]["red_validation_evidence_at_subject_commit"] is True
    for key in ("green_validation_evidence_at_subject_commit", "active_slot_receipt", "slot_transfer",
                "release_order_closure", "wave_closure", "validation_of_any_descendant_or_other_commit"):
        assert terminal["binding_counts_as"][key] is False
    edges = {(e["id"], e["from"], e["to"], e["type"]) for e in MODEL["dependency_model"]["edges"]}
    for edge_id, target in (("e_terminal_red_exact_evidence_not_slot_credit", "ci_receipts_current"),
                            ("e_terminal_red_exact_evidence_not_closure", "release_order_closed_claim"),
                            ("e_terminal_red_exact_evidence_not_source_refresh", "release_index_current"),
                            ("e_terminal_red_exact_evidence_not_wave17_tail", "wave17_fixedpoint_complete")):
        assert (edge_id, "terminal_red_integration_exact_head_validation_evidence", target,
                "evidence_input_not_sufficient") in edges
    rules = {r["id"] for r in MODEL["non_substitution_rules"]}
    assert "terminal_red_exact_head_evidence_is_failure_scoped_not_slot_or_closure" in rules


def test_negative_control_terminal_red_cannot_be_greened_or_gain_transfer_or_closure_effect() -> None:
    mutated = copy.deepcopy(MODEL)
    mutated["terminal_red_exact_head_evidence"]["verdict"] = "green"
    assert any("terminal-red exact-head binding is not red" in p for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_red_exact_head_evidence"]["active_slot_credit_effect"] = "credits_ci_layer"
    assert any("terminal-red exact-head evidence is allowed slot effect" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_red_exact_head_evidence"]["release_order_closure_effect"] = "closes_release_order"
    assert any("terminal-red exact-head evidence is allowed release-order closure effect" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_red_exact_head_evidence"][
        "green_exact_head_validation_would_not_transfer_slots_or_close_a_wave"] = False
    assert any("even green exact-head validation would not transfer slots or close a wave" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["terminal_red_exact_head_evidence"]["binding_counts_as"]["release_order_closure"] = True
    assert any("forbidden evidence through release_order_closure" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["dependency_model"]["edges"] = [
        e for e in mutated["dependency_model"]["edges"]
        if e["id"] != "e_terminal_red_exact_evidence_not_slot_credit"
    ]
    assert any("terminal_red_integration_exact_head_validation_evidence->ci_receipts_current" in p
               for p in mod.model_problems(mutated))

    mutated = copy.deepcopy(MODEL)
    mutated["non_substitution_rules"] = [
        r for r in mutated["non_substitution_rules"]
        if r["id"] != "terminal_red_exact_head_evidence_is_failure_scoped_not_slot_or_closure"
    ]
    assert any("terminal_red_exact_head_evidence_is_failure_scoped_not_slot_or_closure" in p
               for p in mod.model_problems(mutated))


def test_probe_is_machine_readable_and_separates_live_state_from_committed_model() -> None:
    before = MODEL_PATH.read_bytes(), README_PATH.read_bytes()
    p = subprocess.run([sys.executable, str(SCRIPT), "probe"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    assert p.returncode == 0, p.stdout + p.stderr
    live = json.loads(p.stdout)
    assert live["schema"] == mod.PROBE_SCHEMA
    assert live["schema"].endswith("/6")
    assert live["depends_on_head"] is True
    assert live["open_wave"] == "w17"
    freshness = live["freshness_advancement"]
    assert freshness["release_order_verdict"] == live["release_ordering"]["verdict"]
    assert freshness["state"] == "open_at_ci"
    assert freshness["advancement_blocker"] == {"kind": "layer", "layer": "ci"}
    assert freshness["ci_layer_open"] is True
    assert freshness["ci_layer_reading_when_source_stale"] == "not_applicable"
    assert freshness["exact_head_parallel_advancement"]["writes_or_credits_slot_receipts"] is False
    assert live["evaluation"]["freshness_advancement"] == freshness
    assert len(live["slot_files"]) == len(mod.SLOT_FILES)
    assert all(row["present"] for row in live["slot_files"])
    assert all(row["archive_matches"] for row in live["slot_files"])
    receipt_rows = [row for row in live["slot_files"] if row["path"] in mod.RECEIPT_FILES]
    assert all(row["open_layer_semantics"]["slot_layer_credit"] is False for row in receipt_rows)
    assert all("content_fresh_for_current_contents" in row["open_layer_semantics"]["uncredited_axes"]
               for row in receipt_rows)
    assert all(row["open_layer_semantics"]["exact_head_row_may_substitute"] is False
               for row in receipt_rows)
    exact = live["exact_head_evidence"]
    assert "distinct from content_tree_sha256" in exact["tree_comparison_basis"]
    assert live["head_tree"] == mod.git("rev-parse", "HEAD^{tree}")
    assert exact["slot_transfer_effect"] == "none"
    assert exact["release_order_closure_effect"] == "none_by_itself"
    assert exact["wave17_tail_effect"] == "not_established_by_row_alone"
    assert exact["collection_is_lawful_evidence_advancement"] is True
    tracked = exact["tracked_export_bundles"]
    assert tracked["gate_effect"].startswith("none:")
    assert tracked["slot_transfer_effect"] == "none"
    assert tracked["release_order_closure_effect"] == "none_by_itself"
    w23 = next(f for f in tracked["facts"]
               if f["subject_commit"] == "811a912bd6594648034bf5be738e4c2973ff6bb4")
    assert w23["verification_state"] == "consistent"
    assert w23["verification_verdict"] == "red"
    assert w23["latest_full_row"]["source"] == "hosted"
    assert w23["latest_full_row"]["run_id"] == 47789911563
    assert w23["active_slot_write_effect"] == "none"
    assert w23["gate_input_effect"] == "none_not_a_clone_local_gate_row"
    assert w23["release_order_closure_credit"] == "none_by_itself"
    assert w23["wave17_tail_credit"] == "not_established_by_tracked_export_alone"
    assert w23["exactly_current_head_and_tree"] is False
    terminal = live["terminal_green_exact_head_evidence"]
    assert terminal["run_id"] == 48049938119
    assert terminal["subject_commit"] == "888beb69f653aeb1b3b4a30112df14af17df563c"
    assert terminal["verdict"] == terminal["tests_verdict"] == "green"
    assert terminal["active_slot_write_effect"] == terminal["active_slot_credit_effect"] == "none"
    assert terminal["release_order_closure_effect"] == "none_by_itself"
    assert terminal["wave_closure_effect"] == "none"
    assert terminal["wave17_tail_effect"] == "not_wave17_tail_evidence"
    assert terminal["source_or_index_refresh_effect"] == "none"
    assert "does not repair" in terminal["diagnosis"]
    red = live["terminal_red_exact_head_evidence"]
    assert red["run_id"] == 48109241008
    assert red["subject_commit"] == "537ea1fefc3de9433682fb43659dba851e30799f"
    assert red["verdict"] == red["tests_verdict"] == "red"
    assert red["failing_test_count"] == 8
    assert red["full_receipt_stored"] is True
    assert red["extended_receipt_stored"] is False
    assert red["relation_to_head"] in {"head", "ancestor_of_head"}
    assert red["active_slot_write_effect"] == red["active_slot_credit_effect"] == "none"
    assert red["release_order_closure_effect"] == "none_by_itself"
    assert red["wave_closure_effect"] == "none"
    assert red["wave17_tail_effect"] == "not_wave17_tail_evidence"
    assert red["source_or_index_refresh_effect"] == "none"
    assert red["green_exact_head_validation_would_not_transfer_slots_or_close_a_wave"] is True
    assert "scoped failure evidence" in red["diagnosis"]
    assert "would not transfer slots or close a wave" in red["diagnosis"]
    evaluation = live["evaluation"]
    assert evaluation["historical_slot_bytes_preserved_elsewhere"] is True
    actions = {a["action"]: a for a in evaluation["actions"]}
    assert actions["transfer_active_slot"]["lawful"] is False
    assert "owning fixed-point slot step" in actions["transfer_active_slot"]["missing_preconditions"]
    assert actions["collect_exact_head_validation_without_slot_transfer"]["slot_transfer_required"] is False
    assert actions["collect_exact_head_validation_without_slot_transfer"]["advances_exact_head_evidence"] is True
    assert actions["collect_exact_head_validation_without_slot_transfer"]["advances_release_order_freshness"] is False
    assert actions["collect_exact_head_validation_without_slot_transfer"]["advances_slot_receipt_credit"] is False
    assert actions["integrate_source_and_restart_release_order"]["lawful"] is False
    assert actions["integrate_source_and_restart_release_order"]["why"] == "no source movement is currently visible"
    assert actions["integrate_source_and_restart_release_order"]["restart_layer"] == "index"
    assert actions["leave_ci_layer_open_and_report_it"]["diagnostic_only_when_source_stale"] is False
    assert actions["transfer_slot_for_a_later_wave"]["lawful"] is False
    assert actions["claim_wave21_wave_closure"]["lawful"] is False
    assert "copying archived receipt bytes forward as current evidence" in evaluation["forbidden_regardless"]
    assert "treating integration exact-head evidence as wave17 tail evidence" in evaluation["forbidden_regardless"]
    assert (MODEL_PATH.read_bytes(), README_PATH.read_bytes()) == before
