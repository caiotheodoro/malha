"""The red-open closure endgame design and rehearsal (results/ci/closure_endgame.py, D249).

The committed artifact is compared byte for byte with what the program writes. The
state-machine rehearsal is exercised here as a control of the ordering design. No
validation run, hosted download, receipt replacement or real close is performed.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"


def _load(name: str):
    key = f"_malha_test_closure_endgame_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, CI / f"{name}.py")
        sys.modules[key] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[key])
    return sys.modules[key]


ce = _load("closure_endgame")
w18re = _load("w18_repair_endgame")
ra = ce.ra
WAVE = "w17"
PIN = ce.RED_OPEN[WAVE]


def test_the_committed_endgame_artifacts_are_what_the_script_writes():
    lines: list[str] = []
    assert ce.check(WAVE, out=lines.append) == ce.OK, lines
    for p, text in ce.outputs(WAVE).items():
        assert p.read_text() == text


def test_the_start_state_is_the_verifier_reported_red_open_state_recomputed_from_git():
    rec = ce.build(WAVE)
    start = rec["start_state"]
    assert rec["problems"] == []
    assert start["commit"] == PIN["red_open_head"]
    assert start["ledger"]["last_event"] == "pushed_head_entry"
    assert start["ledger"]["pushed_head_entry"] == PIN["pushed_head_entry"]
    assert start["closing_record_present"] is False
    assert start["closing_outcome_present"] is False
    assert start["release_closure"]["stale_for_the_red_open_head"] is True
    assert start["red_hosted_run"]["run_id"] == PIN["red_run_id"]
    assert start["red_hosted_run"]["stored_at_the_red_open_head"] is False
    assert len(start["slot_receipts"]) == 3
    assert all(r["bytes_are_the_prior_wave_archive_copy"] is True for r in start["slot_receipts"])
    assert len(set(start["slot_run_commits"])) == 1
    assert start["slot_run_commits"][0] != start["commit"]


def test_the_order_puts_disclosure_repair_replacement_and_exact_head_validation_where_they_must_be():
    order = ce.ordering(WAVE)
    ids = [x["id"] for x in order]
    assert ids == [
        "disclose_the_red_attempt", "finish_source_repairs", "clean_exact_checkout",
        "open_the_new_walk_without_push_permission", "push_the_rebuilt_contents_once",
        "enter_and_push_the_new_pushed_head", "replace_the_local_receipt",
        "replace_the_hosted_receipts", "render_record_outcome_and_atomic_receipt_commit",
        "release_close_after_the_receipt_commit", "exact_head_validation_before_tail_push",
        "push_the_tail_once", "observe_the_hosted_exact_head", "verify_the_closed_fixed_point"]
    assert ids.index("disclose_the_red_attempt") < ids.index("verify_the_closed_fixed_point")
    assert ids.index("enter_and_push_the_new_pushed_head") < ids.index("replace_the_local_receipt")
    assert ids.index("replace_the_local_receipt") < ids.index("render_record_outcome_and_atomic_receipt_commit")
    assert ids.index("render_record_outcome_and_atomic_receipt_commit") < ids.index("release_close_after_the_receipt_commit")
    assert ids.index("release_close_after_the_receipt_commit") < ids.index("exact_head_validation_before_tail_push")
    assert ids.index("exact_head_validation_before_tail_push") < ids.index("push_the_tail_once")
    assert "without `CLOSURE_FLAGS=--push`" in order[3]["action"]


def test_the_rehearsal_valid_sequence_and_every_negative_control_are_as_expected():
    reh = ce.rehearsal()
    assert reh["all_as_expected"] is True
    assert reh["valid_sequence"]["all_as_expected"] is True
    assert reh["valid_sequence"]["final_state"]["verified"] is True
    assert reh["control_coverage"]["missing"] == []
    assert len(reh["negative_controls"]) >= len(ce.CONTROLS) - 1
    assert all(x["as_expected"] for x in reh["negative_controls"])


def test_direct_negative_controls_tail_push_red_disclosure_and_receipt_replacement():
    state, events = ce.play(ce.VALID_SEQUENCE)
    assert state["verified"] and not events[-1]["refused"]

    before_release, _ = ce.play(ce.VALID_SEQUENCE[:11])
    changed, bad = ce.apply_action(before_release, "release_close")
    assert changed is before_release and bad["control"] == "atomic_receipt_commit_before_release_close"

    before_tail, _ = ce.play(ce.VALID_SEQUENCE[:13])
    changed, bad = ce.apply_action(before_tail, "push_tail")
    assert changed is before_tail and bad["control"] == "exact_head_green_before_tail_push"

    red_exact, _ = ce.play(ce.VALID_SEQUENCE[:13] + [("run_exact_head", "red"), ("export_exact_head_row", None)])
    changed, bad = ce.apply_action(red_exact, "push_tail")
    assert changed is red_exact and bad["control"] == "exact_head_green_before_tail_push"

    disclosed, _ = ce.play([("store_red_disclosure", None)])
    changed, bad = ce.apply_action(disclosed, "replace_red_disclosure")
    assert changed is disclosed and bad["control"] == "red_run_disclosure_append_only"

    before_entry, _ = ce.play(ce.VALID_SEQUENCE[:5])
    changed, bad = ce.apply_action(before_entry, "replace_local_receipt", "green_current")
    assert changed is before_entry and bad["control"] == "receipt_replacement_after_entry"


def test_the_red_run_is_a_typed_pin_and_integration_stored_it_as_red_evidence():
    assert ra.PINNED[WAVE] == {"branch": PIN["branch"], "commit": PIN["red_open_head"],
                              "run_id": PIN["red_run_id"]}
    rec = ra.record(WAVE)
    # D256: integration has executed the first endgame step. The stored run is failure
    # evidence, never a counted validation receipt.
    assert rec["verdict"] == "not_success"
    assert rec["attempts_counted_as_validation_runs"] == []
    assert all(not x.get("counted") for x in rec["artifacts"])
    assert (CI / ra.STORE / WAVE / ra.OBS).exists()
    artifact = json.loads((CI / "closure_endgame" / WAVE / "ENDGAME.json").read_text())
    assert artifact["red_run_disclosure_control"]["run_attempts_pin_present"] is True
    assert artifact["red_run_disclosure_control"]["fetch_is_part_of_real_close_not_of_this_lane"] is True


def test_the_operator_commands_withhold_fixedpoint_push_permission_and_validate_before_tail_push():
    text = (CI / "closure_endgame" / WAVE / "OPERATOR_COMMANDS.md").read_text()
    assert "make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame" in text
    assert "CLOSURE_FLAGS=--push" not in text
    assert text.index("make final-head-tests-run") < text.index("# If the exact-head run is red") \
        < text.index("git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha", text.index("make final-head-tests-run"))
    assert "STOP here" in text and "do not push the" in text
    assert "make final-head-tests-observe" in text and "make closure-verify CLOSURE_WAVE=w17" in text


def test_the_script_claims_no_close_and_no_receipt_work():
    text = (CI / "closure_endgame" / WAVE / "README.md").read_text()
    assert "not a close, not a validation receipt" in text
    assert "Integration executes the real close" in text
    assert "no receipt was run or replaced by this lane" in text
    assert "no hosted artifact was downloaded by this lane" in text
    assert "no ledger row was appended, rewritten or deleted" in text


# --------------------------------------------------------- wave-18 repair ordering (D258)


def test_the_committed_w18_repair_endgame_artifacts_are_what_the_script_writes():
    lines: list[str] = []
    assert w18re.check(out=lines.append) == w18re.OK, lines
    for p, text in w18re.outputs().items():
        assert p.read_text() == text


def test_the_w18_red_evidence_is_stored_failure_evidence_not_validation():
    rec = w18re.build()
    assert rec["problems"] == []
    ev = rec["wave18_red_evidence"]
    assert ev["pin"] == w18re.PIN
    assert ev["final_head_evidence"]["verdict"] == "final_head_run_red_stored"
    assert ev["final_head_evidence"]["run_conclusion"] == "failure"
    assert ev["final_head_evidence"]["tests_verdict"] == "red"
    assert ev["run_attempts"]["verdict"] == "not_success"
    assert ev["run_attempts"]["counted_as_validation_runs"] == []
    assert "tests.test_arxiv_package::test_committed_manifest_matches_the_paper_sources" in \
        ev["final_head_evidence"]["failing_tests"]


def test_the_w18_repair_order_puts_evidence_source_cascade_push_blocks_and_verification_in_order():
    ids = [x["id"] for x in w18re.ordering()]
    assert ids[:3] == [
        "pin_the_wave18_red_exact_head", "store_the_wave18_red_final_head_once",
        "store_every_wave18_attempt_once"]
    assert ids.index("store_every_wave18_attempt_once") < ids.index("finish_source_repairs_before_closure")
    assert ids.index("finish_source_repairs_before_closure") < ids.index("rebuild_source_phase_artifacts_first")
    assert ids.index("rebuild_source_phase_artifacts_first") < ids.index("rebuild_release_layers_in_dependency_order")
    assert ids.index("rebuild_release_layers_in_dependency_order") < ids.index("push_and_observe_the_integration_branch")
    assert ids.index("push_and_observe_the_integration_branch") < ids.index("reconcile_the_repair_into_the_exact_w17_branch")
    assert ids.index("reconcile_the_repair_into_the_exact_w17_branch") < ids.index("open_the_w17_walk_without_push_permission")
    assert ids.index("push_only_at_the_two_fixedpoint_blocks") < ids.index("replace_receipts_and_close_atomically")
    assert ids.index("validate_export_and_only_then_push_the_tail") < ids.index("observe_hosted_exact_head_then_verify")
    action = {x["id"]: x["action"] for x in w18re.ordering()}
    assert "without CLOSURE_FLAGS=--push" in action["open_the_w17_walk_without_push_permission"]
    assert "final-head-tests-run" in action["validate_export_and_only_then_push_the_tail"]
    assert "final-head-export" in action["validate_export_and_only_then_push_the_tail"]
    assert "closure-verify CLOSURE_WAVE=w17" in action["observe_hosted_exact_head_then_verify"]


def test_the_w18_repair_rehearsal_and_direct_negative_controls_are_as_expected():
    reh = w18re.rehearsal()
    assert reh["all_as_expected"] is True
    assert reh["valid_sequence"]["final_state"]["verified"] is True
    assert reh["control_coverage"]["missing"] == []
    assert all(x["as_expected"] for x in reh["negative_controls"])

    before_layers, _ = w18re.play(w18re.VALID_SEQUENCE[:2])
    changed, bad = w18re.apply_action(before_layers, "rebuild_release_layers")
    assert changed is before_layers and bad["control"] == "source_package_before_release_layers"

    before_tail, _ = w18re.play(w18re.VALID_SEQUENCE[:13])
    changed, bad = w18re.apply_action(before_tail, "push_tail")
    assert changed is before_tail and bad["control"] == "exact_head_green_before_tail_push"

    red_exact, _ = w18re.play(w18re.VALID_SEQUENCE[:13] + [("run_exact_head", "red"), ("export_exact_head_row", None)])
    changed, bad = w18re.apply_action(red_exact, "push_tail")
    assert changed is red_exact and bad["control"] == "exact_head_green_before_tail_push"


def test_the_w18_operator_commands_keep_push_permission_behind_exact_head_evidence():
    text = (CI / "closure_endgame" / "w18_repair" / "OPERATOR_COMMANDS.md").read_text()
    assert "make final-head-tests-check" in text and "make run-attempts-check" in text
    assert "make closure-fixedpoint-run CLOSURE_WAVE=w17 CLOSURE_SESSION=w17-endgame" in text
    assert "CLOSURE_FLAGS=--push" not in text
    first_push = text.index("git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha")
    assert "only at the `pushed` block" in text[first_push:first_push + 100]
    assert text.index("make final-head-tests-run") < text.index("make final-head-export") \
        < text.index("git push origin HEAD:refs/heads/hillclimb/w17-integrated-malha", text.index("make final-head-tests-run"))
    assert "make final-head-tests-observe" in text and "make closure-verify CLOSURE_WAVE=w17" in text


def test_the_w18_repair_artifact_claims_no_close_and_preserves_red_evidence():
    text = (CI / "closure_endgame" / "w18_repair" / "README.md").read_text()
    assert "not a close, not a validation receipt" in text
    assert "stored failure evidence" in text
    assert "counted validation receipts for nothing" in text
    assert "no wave-17 ledger row was appended, rewritten or deleted" in text
    assert "preserved, not overwritten or hidden" in text
