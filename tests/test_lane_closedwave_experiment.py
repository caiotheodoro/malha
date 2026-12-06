"""The exact current-byte closed-wave experiment runner (D274)."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


ce = _load("scripts/lane_closedwave_experiment.py", "_test_lane_closedwave_experiment")
lt = ce.lt

W16_RECEIPT = "0d78a2977afaf09c48485dce5662f7580710f746"
W16_CLOSED = "b881778410975b6e172cf2c6d17b8ab668ac1cb4"
PAIR = {"receipt_commit": "a" * 40, "closed_head": "b" * 40, "valid": True,
        "problems": [], "facts": {}}


def fake_scan(rows, pair=None, scan_input_problems=None, false_promotions=None):
    pair = PAIR if pair is None else pair
    states = {}
    for row in rows:
        states[row["state"]] = states.get(row["state"], 0) + 1
    return {"schema": cr_schema(), "decision": "D263", "wave": "w99",
            "candidate_pair": pair, "scan_input_problems": scan_input_problems or [],
            "false_promotions": false_promotions or [], "targets": rows, "states": states,
            "live_closure_state": {}, "candidate_inference": "explicit_candidate",
            "experiment_command": None,
            "non_promotion": "scan"}


def cr_schema():
    return "malha-lane-closedwave-readiness-scan/1"


def ready_row(target="a-check"):
    return {"target": target, "placement": lt.WORKER, "wanted": lt.CLOSED,
            "state": "ready_to_run_closed_wave_experiment",
            "current_byte_holds_at_both_records": [], "promotion_action_taken": "none",
            "current_byte_facts": {"applicable_to_current_entry_bytes": True,
                                  "program_bytes": [{"path": "scripts/x.py",
                                                      "receipt_commit_blob": "blob-x",
                                                      "current_blob": "blob-x",
                                                      "same_bytes": True}]},
            "verdicts_in_candidate_pair_records": []}


def experiment_record(pair, targets, verdict="holds_at_both"):
    return {"schema": lt.SCHEMA_EXPERIMENT, "decision": lt.DECISION,
            "receipt_commit": pair["receipt_commit"], "closed_head": pair["closed_head"],
            "closed_head_descends_from_receipt_commit": True,
            "content_tree_sha256": {"receipt_commit": "x", "closed_head": "x"},
            "same_contents_outside_results_ci": True, "paths_changed_between": [],
            "targets": [{"target": t, "expect_exit": 0,
                         "receipt_commit": {"exit_code": 0, "says": []},
                         "closed_head": {"exit_code": 0, "says": []},
                         "verdict": verdict} for t in targets],
            "targets_selected": list(targets), "limits": []}


def applicable(monkeypatch):
    monkeypatch.setattr(ce.cr, "current_byte_facts", lambda target, receipt, root: {
        "target": target, "applicable_to_current_entry_bytes": True})
    monkeypatch.setattr(ce.cr.cd, "blob_at", lambda ref, rel, root: "blob-x")


def install_scan(monkeypatch, scan):
    monkeypatch.setattr(ce.cr, "scan", lambda *args, **kwargs: scan)


def test_the_open_wave17_state_refuses_to_run_and_no_experiment_is_started(monkeypatch):
    def forbidden(**kwargs):
        raise AssertionError("the runner started an experiment without a validated pair")

    monkeypatch.setattr(ce.lt, "experiment", forbidden)
    plan = ce.evaluate("w17", root=ROOT)
    assert plan["runnable"] is False
    assert plan["exact_command"] is None
    assert plan["target_states"] == {"waiting_for_validated_closed_wave_pair": [
        "revenue-field-cascade-check", "run-attempts-check", "slot-handover-rehearsal-check",
        "slot-transition-check"]}
    assert "no receipt-commit/closed-head pair is visible or supplied" in plan["premise_failures"]
    rec, rc = ce.execute("w17", root=ROOT)
    assert rc == ce.REFUSED and rec["execution"]["ran"] is False
    assert rec["execution"]["promotion_action_taken"] == "none"


def test_the_valid_wave16_pair_is_refused_as_evidence_of_other_entry_bytes(monkeypatch):
    def forbidden(**kwargs):
        raise AssertionError("the runner started an experiment of superseded bytes")

    monkeypatch.setattr(ce.lt, "experiment", forbidden)
    plan = ce.evaluate("w16", W16_RECEIPT, W16_CLOSED, ROOT)
    assert plan["scan"]["candidate_pair"]["valid"] is True
    assert plan["target_states"] == {"blocked_candidate_pair_is_of_other_entry_bytes": [
        "revenue-field-cascade-check", "run-attempts-check", "slot-handover-rehearsal-check",
        "slot-transition-check"]}
    assert plan["runnable"] is False and plan["exact_command"] is None
    rec, rc = ce.execute("w16", W16_RECEIPT, W16_CLOSED, root=ROOT)
    assert rc == ce.REFUSED and rec["execution"]["ran"] is False


def test_a_ready_current_byte_pair_runs_exactly_the_ready_shard_and_writes_without_promotion(
        monkeypatch, tmp_path):
    install_scan(monkeypatch, fake_scan([ready_row("a-check"), ready_row("b-check")]))
    applicable(monkeypatch)
    plan = ce.evaluate("w99", PAIR["receipt_commit"], PAIR["closed_head"], tmp_path)
    assert plan["runnable"] is True
    assert plan["exact_command"] == (
        "make lane-closedwave-experiment CLOSEDWAVE_WAVE=w99 "
        f"RECEIPT_COMMIT={PAIR['receipt_commit']} CLOSED_HEAD={PAIR['closed_head']}")
    calls = []

    def fake_experiment(receipt, closed, root, only, out):
        calls.append((receipt, closed, list(only)))
        out("two scratch clones")
        return experiment_record(PAIR, only)

    (tmp_path / "scripts").mkdir()
    make = tmp_path / "Makefile"
    table = tmp_path / "scripts" / "lane_check_tier.py"
    make.write_text("original makefile\n")
    table.write_text("original table\n")
    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=fake_experiment)
    assert rc == ce.OK
    assert calls == [(PAIR["receipt_commit"], PAIR["closed_head"], ["a-check", "b-check"])]
    written = tmp_path / rec["execution"]["written_record"]["path"]
    assert written.is_file()
    committed = json.loads(written.read_text())
    assert [t["target"] for t in committed["targets"]] == ["a-check", "b-check"]
    assert all(t["verdict"] == "holds_at_both" for t in committed["targets"])
    assert rec["execution"]["promotion_action_taken"] == "none"
    assert rec["execution"]["watched_source_files_unchanged"] is True
    assert make.read_text() == "original makefile\n" and table.read_text() == "original table\n"
    assert not (tmp_path / "scripts" / "lane_check_tier.py").read_text().endswith("promoted\n")


@pytest.mark.parametrize("verdict", ["flips_to_fail", "fails_at_both", "flips_to_hold"])
def test_a_negative_or_flipping_row_is_written_as_evidence_and_still_not_promoted(
        monkeypatch, tmp_path, verdict):
    install_scan(monkeypatch, fake_scan([ready_row("a-check")]))
    applicable(monkeypatch)

    def fake_experiment(receipt, closed, root, only, out):
        return experiment_record(PAIR, only, verdict=verdict)

    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=fake_experiment)
    assert rc == ce.OK
    assert rec["execution"]["verdicts"] == {"a-check": verdict}
    assert rec["execution"]["negative_or_flip_rows"] == ["a-check"]
    assert rec["execution"]["holds_at_both"] == []
    assert json.loads((tmp_path / rec["execution"]["written_record"]["path"]).read_text())[
        "targets"][0]["verdict"] == verdict
    assert rec["execution"]["promotion_action_taken"] == "none"


def test_a_returned_record_of_the_wrong_pair_or_wrong_shard_is_refused_before_write(
        monkeypatch, tmp_path):
    install_scan(monkeypatch, fake_scan([ready_row("a-check")]))
    applicable(monkeypatch)

    def wrong_pair(receipt, closed, root, only, out):
        rec = experiment_record(PAIR, only)
        rec["closed_head"] = "c" * 40
        return rec

    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=wrong_pair)
    assert rc == ce.REFUSED
    assert any("closed_head" in p for p in rec["execution"]["problems"])
    assert not list((tmp_path / lt.OUT_DIR).glob("experiment_*.json"))

    def wrong_shard(receipt, closed, root, only, out):
        return experiment_record(PAIR, ["a-check", "unselected-check"])

    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=wrong_shard)
    assert rc == ce.REFUSED
    assert any("exactly the selected target shard" in p for p in rec["execution"]["problems"])
    assert not list((tmp_path / lt.OUT_DIR).glob("experiment_*.json"))


def test_current_byte_applicability_is_rechecked_after_the_run_before_any_write(
        monkeypatch, tmp_path):
    install_scan(monkeypatch, fake_scan([ready_row("a-check")]))
    monkeypatch.setattr(ce.cr, "current_byte_facts", lambda target, receipt, root: {
        "target": target, "applicable_to_current_entry_bytes": False,
        "program_bytes": [{"path": "scripts/x.py", "same_bytes": False}]})
    monkeypatch.setattr(ce.cr.cd, "blob_at", lambda ref, rel, root: "blob-x")

    def fake_experiment(receipt, closed, root, only, out):
        return experiment_record(PAIR, only)

    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=fake_experiment)
    assert rc == ce.REFUSED and rec["execution"]["ran"] is True
    assert any("current entry bytes moved" in p for p in rec["execution"]["problems"])
    assert rec["execution"]["written_record"] is None
    assert not list((tmp_path / lt.OUT_DIR).glob("experiment_*.json"))


def test_an_entry_program_that_differs_inside_the_pair_is_not_current_byte_evidence(
        monkeypatch, tmp_path):
    install_scan(monkeypatch, fake_scan([ready_row("a-check")]))
    applicable(monkeypatch)
    monkeypatch.setattr(ce.cr.cd, "blob_at",
                        lambda ref, rel, root: "other-blob" if ref == PAIR["closed_head"] else "blob-x")

    def forbidden(**kwargs):
        raise AssertionError("a pair-internal byte difference did not block the experiment")

    plan = ce.evaluate("w99", PAIR["receipt_commit"], PAIR["closed_head"], tmp_path)
    assert plan["runnable"] is False
    assert plan["scan_ready_targets_before_pair_internal_byte_check"] == ["a-check"]
    assert plan["ready_targets"] == []
    assert plan["pair_internal_byte_problems"]["a-check"]["problem"] == (
        "entry_program_blob_differs_inside_candidate_pair")
    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=forbidden)
    assert rc == ce.REFUSED and rec["execution"]["ran"] is False
    assert any("different entry-program bytes inside" in p for p in rec["execution"]["problems"])


def test_a_false_promotion_anywhere_blocks_the_runner_even_when_another_row_is_ready(monkeypatch, tmp_path):
    false_row = {"target": "false-check", "placement": lt.CLOSED, "wanted": None,
                 "state": "false_promotion_no_current_byte_hold",
                 "current_byte_holds_at_both_records": [], "promotion_action_taken": "none"}
    scan = fake_scan([false_row, ready_row("a-check")], false_promotions=["false-check"])
    install_scan(monkeypatch, scan)
    applicable(monkeypatch)

    def forbidden(**kwargs):
        raise AssertionError("a false promotion did not block the experiment")

    rec, rc = ce.execute("w99", PAIR["receipt_commit"], PAIR["closed_head"], write=True,
                         root=tmp_path, experiment_fn=forbidden)
    assert rc == ce.REFUSED and rec["execution"]["ran"] is False
    assert any("false promotion" in p for p in rec["execution"]["problems"])


def test_an_existing_same_pair_shard_is_never_overwritten_except_through_the_merge_rules(tmp_path):
    one = experiment_record(PAIR, ["a-check"])
    two = experiment_record(PAIR, ["b-check"])
    first = ce.write_experiment_record(one, tmp_path)
    assert first["action"] == "written"
    with pytest.raises(ce.WriteRefusal):
        ce.write_experiment_record(two, tmp_path, merge=False)
    merged = ce.write_experiment_record(two, tmp_path, merge=True)
    assert merged["action"] == "merged_into_existing_record"
    path = tmp_path / first["path"]
    rec = json.loads(path.read_text())
    assert [t["target"] for t in rec["targets"]] == ["a-check", "b-check"]
    assert len(rec["merged_from_runs"]) == 2
    same = ce.write_experiment_record(json.loads(path.read_text()), tmp_path, merge=True)
    assert same["action"] == "already_present_identical"


def test_the_make_targets_and_lane_table_keep_the_runner_operator_invoked_and_unpromoted():
    mk = (ROOT / "Makefile").read_text()
    plan = re.search(r"^lane-closedwave-experiment-plan:.*\n\t([^\n]+)", mk, re.MULTILINE)
    run = re.search(r"^lane-closedwave-experiment:.*\n\t([^\n]+)", mk, re.MULTILINE)
    assert plan and "lane_closedwave_experiment.py plan" in plan.group(1)
    assert "--write" not in plan.group(1)
    assert run and "lane_closedwave_experiment.py run" in run.group(1)
    assert "--write --merge" in run.group(1)
    rows = {r["target"]: r for r in lt.TABLE}
    assert rows["lane-closedwave-experiment-plan"]["role"] == lt.TOOL
    assert rows["lane-closedwave-experiment"]["role"] == lt.BUILDER
    for target in ("lane-closedwave-experiment-plan", "lane-closedwave-experiment"):
        assert rows[target]["placement"] == lt.WORKER
        assert rows[target]["wanted"] is None
    assert lt.WORKER_JUSTIFICATIONS["lane-closedwave-experiment"] == {"kind": lt.BUILDER_WRITES}
    for target in ("slot-transition-check", "slot-handover-rehearsal-check", "run-attempts-check",
                   "revenue-field-cascade-check"):
        assert rows[target]["placement"] == lt.WORKER
        assert lt.WORKER_JUSTIFICATIONS[target]["kind"] == lt.AWAITING_CLOSED_EXPERIMENT
