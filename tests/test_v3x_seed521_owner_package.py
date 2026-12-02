"""Lane `seed521-lineage-migration-package`: the owner's package for seed 521.
No figure is typed here: each expectation is a relation between generated
values, or between the artifact and another committed file. No world is built
and no clone is made; `make seed521-owner-package` rebuilds the artifact."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def op():
    return _load("v3x_seed521_owner_package")


@pytest.fixture(scope="module")
def doc(op):
    return json.loads(op.OUT.read_text())


def test_read_only_check_passes_and_the_owner_has_not_decided(op):
    assert op.check() == []
    assert not op.OWNER_DECISION.exists()
    assert op.current_state() == {"state": "awaiting_owner_decision", "option": None,
                                  "problems": []}


def test_every_closure_check_holds_and_none_is_vacuous(doc):
    assert doc["closure"]["all_hold"] and all(doc["closure"]["checks"].values())
    c = doc["W_whole_designs"]["cell_by_cell"]
    assert c["cells_whose_loss_differs"] > 0
    assert c["world_arm_cells_read_under_both_children"] > c["cells_whose_loss_differs"]
    s = doc["A_attacks"]["summary"]
    assert s["attacks"] == s["attacks_refused"] > 0 and not s["attacks_survived"]
    assert s["controls"] == s["controls_accepted"] > 0 and not s["vacuous"]
    assert all(g["attacks"] > 0 and g["controls"] > 0 for g in s["by_group"].values())


def test_nothing_is_adopted_or_applied_and_the_artifact_of_record_is_untouched(op, doc):
    assert doc["adopted_here"] == [] and not any(op.applied_now().values())
    proto = json.loads((ROOT / op.ADOPTION_PROTOCOL).read_text())
    assert hashlib.sha256((ROOT / op.SCRIPT).read_bytes()).hexdigest() == proto["sha256"][op.SCRIPT]
    w = doc["W_whole_designs"]["committed_child"]
    assert w["build_is_ADOPTION_json_byte_for_byte"]
    assert w["sha256_of_the_build"] == w["sha256_of_ADOPTION_json"] == \
        hashlib.sha256((ROOT / op.ADOPTION).read_bytes()).hexdigest()
    assert not (ROOT / op.CORRECTED).exists() and not (ROOT / op.CORRECTED_PROTOCOL).exists()
    assert doc["artifact_of_record"]["decision_by_rule"] == json.loads(
        (ROOT / op.ADOPTION).read_text())["decision_by_rule"]


def test_draft_build_is_the_registered_reading_and_moves_no_verdict(op, doc):
    d = doc["W_whole_designs"]["draft_child"]
    post = json.loads((ROOT / op.POSTANCHOR).read_text())
    assert d["every_block_equals_ADOPTION_POSTANCHOR"]
    assert set(d["blocks_equal_to_ADOPTION_POSTANCHOR"]) == set(op.ln.BLOCKS)
    assert d["decision_by_rule"] == post["decision_by_rule"]
    assert d["retroactive_readings"] == post["retroactive_readings"]
    assert d["verdicts_that_differ_from_the_artifact_of_record"] == []
    assert d["sha256"] == hashlib.sha256(op.children()["draft"].encode()).hexdigest()


def test_moved_cells_are_the_cells_the_lineage_artifact_predicts(op, doc):
    lineage = json.loads((ROOT / op.LINEAGE).read_text())
    back = {v: k for k, v in op.CELLS.items()}
    want = set()
    for name, by_gen in lineage["P_reached_worlds_through_the_adoption_child"]["worlds"].items():
        for g, ws in by_gen.items():
            for seed, w in ws.items():
                for arm, by_eng in w["arms"].items():
                    for eng, c in by_eng.items():
                        if op.D(c["committed_minus_draft_brl"]) != 0:
                            want.add((name, back[(g, eng)], int(seed), arm,
                                      op.D(c["committed_minus_draft_brl"])))
    got = {(r["design"], back[(r["generator"], r["engine"])], r["seed"], r["arm"],
            op.D(r["committed_minus_draft_brl"]))
           for r in doc["W_whole_designs"]["cell_by_cell"]["cells"]}
    assert got == want and want


def test_both_paths_are_walked_back_and_the_unclean_rollback_is_recorded(doc):
    m = doc["M_migration_rehearsal"]
    assert m["every_step_holds"]
    steps = {s["step"]: s for s in m["P_patch"] + m["G_gen3"]}
    assert steps["P3_guards_with_the_draft_applied"]["observed"]["seed521_lineage_check_exit"] != 0
    assert steps["G2_guards_with_the_drafts_applied"]["observed"]["frozen_gate_exit"] != 0
    for last in ("P6_rollback_after_the_commit", "G5_rollback_by_checkout"):
        o = steps[last]["observed"]
        assert o["git_status"] == [] and o["frozen_gate_exit"] == 0 \
            and o["seed521_lineage_check_exit"] == 0
    g4 = steps["G4_rollback_by_reverse_apply"]["observed"]
    assert g4["clone_clean"] == m["reverse_apply_is_a_clean_rollback_of_the_generator_drafts"]
    assert g4["clone_clean"] == (g4["left_in_the_clone"] == [])


def test_attacks_run_now_give_the_recorded_outcomes(op, doc):
    assert op.attacks_part(doc["W_whole_designs"]) == doc["A_attacks"]


def test_a_mutant_whose_target_text_is_missing_is_vacuous_not_refused(op, monkeypatch):
    monkeypatch.setattr(op, "MUTANTS", [("no such text", "this text is not in decide()", "x")])
    rows = op.rule_attacks()["rows"]
    assert [r["outcome"] for r in rows if r["attack"] == "no such text"] == ["vacuous"]


def test_the_restated_rule_is_not_a_copy_of_decide(op):
    """One hand-built case per branch, so the enumeration is not the only witness."""
    ev = {k: True for k in op.ad.EVIDENCE}
    pre = {k: True for k in op.ad.PRECONDITIONS}
    retro = {"X1_anchor": True, "X2_committed_floor_rows_would_change": 0,
             "X3_agent_rows_fed_by_the_frozen_engine": 0}
    assert op.rule_spec(ev, retro, pre)["src_adoption_now"] == "adopt"
    assert op.rule_spec(ev, retro, pre)["retroactive_use"][2] == "none found"
    one = min(ev)
    assert op.rule_spec({**ev, one: None}, retro, pre)["src_adoption_now"] == "defer"
    assert op.rule_spec({**ev, one: False}, retro, pre)["design_of_record"] == "withdraw"
    assert op.rule_spec(ev, {**retro, "X1_anchor": False}, pre)["retroactive_use"][2] == \
        "not interpreted"


def test_a_tampered_copy_is_refused_and_the_committed_file_is_not(op):
    adopt = json.loads((ROOT / op.ADOPTION).read_text())
    post = json.loads((ROOT / op.POSTANCHOR).read_text())
    pins = json.loads((ROOT / op.LINEAGE).read_text())["sha256"]
    assert op.verify_adoption(adopt, post, pins, (ROOT / op.ADOPTION).read_bytes()) == []
    bad = copy.deepcopy(adopt)
    bad["decision_by_rule"]["src_adoption_now"]["verdict"] = "adopt"
    assert "V2_verdict_is_what_the_rule_returns" in op.verify_adoption(bad, post, pins)


def test_owner_file_rules(op):
    clean = {k: False for k in op.applied_now()}
    text = "## D900 control (2031-01-02)\n"
    ok = op.decision_template("K_keep", "0" * 64)
    ok.update(decided_by="the owner", date="2031-01-02", decisions_entry="D900")
    assert op.owner_state(ok, clean, text, "0" * 64)["problems"] == []
    assert op.owner_state(ok, clean, text, "1" * 64)["problems"]
    assert op.owner_state(ok, clean, "", "0" * 64)["problems"]
    applied = {**clean, "adoption_script_differs_from_the_hashed_file": True}
    assert op.owner_state(None, applied, text, "0" * 64)["state"] == "applied_without_a_decision"
    assert op.owner_state(ok, applied, text, "0" * 64)["problems"]


def test_run_refuses_without_an_owner_decision_and_writes_nothing(op):
    before = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                            text=True, check=True).stdout
    for option in ("P_patch", "G_adopt_gen3"):
        for rollback in (False, True):
            assert op.run_in_tree(option, rollback) == 2
    after = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout
    assert before == after and not any(op.applied_now().values())


def test_generated_files_are_the_script_s_and_the_entry_types_no_reading(op, doc):
    assert op.NOTE.read_text() == op.render(doc)
    assert op.PROTOCOL_DRAFT.read_text() == op.corrected_protocol_text()
    draft = json.loads(op.PROTOCOL_DRAFT.read_text())
    assert draft["status"].startswith("DRAFT") and draft["artifact"] == op.CORRECTED
    text = (ROOT / op.DECISIONS).read_text()
    head = [ln for ln in text.splitlines() if ln.startswith("## ") and f"`{op.LANE}`" in ln]
    assert len(head) == 1 and "POST HOC" in head[0] and "nothing is adopted" in head[0]
    body = text.split(head[0], 1)[1].split("\n## D", 1)[0]
    assert "**Reversal.**" in body and "BRL" not in body and "R$" not in body
    for c in doc["W_whole_designs"]["cell_by_cell"]["cells"]:
        assert c["committed_minus_draft_brl"] not in body
