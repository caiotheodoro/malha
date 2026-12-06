"""Seed-521 owner execution readiness: generated inventory, guard-neutral
repair plan, missing-evidence matrix and machine-checked consequences. The
tests are read-only: no clone, no world, no patch and no owner decision."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "v3x_seed521_execution_readiness"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


er = _load()


def test_read_only_check_passes_on_the_committed_files():
    assert er.check() == []


def test_committed_report_and_rendering_are_exactly_what_the_script_writes():
    rep = er.build()
    assert er.REPORT.read_text() == er._canon(rep)
    assert er.DOC.read_text() == er.render(rep)
    assert rep["_schema"] == er.SCHEMA
    assert rep["lane"] == "seed521-owner-implementation-readiness"


def test_path_keyed_input_pins_make_the_downstream_cascade_edge_explicit():
    rep = er.build()
    expected = {rel: er._sha(ROOT / rel) for rel in er.INPUTS.values()}
    assert rep["inputs_sha256_by_path"] == dict(sorted(expected.items()))
    assert rep["inputs_sha256"]["decision_consequence"] == expected[er.CONSEQUENCE]
    assert rep["inputs_sha256_by_path"][er.CONSEQUENCE] == expected[er.CONSEQUENCE]
    assert rep["inputs_sha256_by_path"][er.READINESS] == expected[er.READINESS]


def test_nothing_is_decided_applied_or_counterfactually_invented():
    rep = er.build()
    assert rep["verdict"]["option_chosen_here"] is None
    assert rep["verdict"]["owner_decision_exists"] is False
    assert rep["owner_decision"]["exists"] is False
    assert rep["in_this_tree"] == {
        "owner_decision_file_exists": False,
        "generator_gate_file_exists": False,
        "p_corrected_protocol_exists": False,
        "patch_application_or_reversion_run_here": False,
    }
    assert rep["verdict"]["no_agent_counterfactual_invented"] is True
    assert rep["verdict"]["negative_result_preserved"] is True
    assert not (ROOT / er.OWNER_DECISION).exists()
    assert not (ROOT / er.DRAFT_GATE).exists()
    assert not (ROOT / er.P_PROTOCOL_OUT).exists()


def test_exact_patch_inventory_targets_and_package_pins():
    rep = er.build()
    package = json.loads((ROOT / er.PACKAGE).read_text())
    rehearsal = json.loads((ROOT / er.REHEARSAL).read_text())
    inv = rep["I_patch_application_reversion_inventory"]["by_option"]
    assert inv["K_keep"]["patches"] == []
    assert inv["W_withdraw"]["patches"] == []
    p_rows = inv["P_patch"]["patches"]
    assert p_rows[0]["path"] == er.P_PATCH
    assert p_rows[0]["target_files"] == [er.ADOPTION_SCRIPT]
    g_rows = inv["G_adopt_gen3"]["patches"]
    assert [x["path"] for x in g_rows] == [er.G_SRC_PATCH, er.G_GATE_PATCH]
    assert sorted(f for x in g_rows for f in x["target_files"]) == [
        "src/malha/cli.py",
        "src/malha/engine/invariants.py",
        "src/malha/eval/runner.py",
        "src/malha/forge/__init__.py",
        "src/malha/forge/defects.py",
        "src/malha/forge/gate.py",
        "src/malha/forge/generator.py",
        "src/malha/forge/ledger.py",
        "src/malha/oracle/oracle.py",
    ]
    for opt in er.OPTIONS:
        for row in inv[opt]["patches"]:
            if row["path"].endswith(".patch"):
                assert row["sha256"] == package["sha256"][row["path"]]
                assert row["matches_owner_package_pin"] is True
            assert row["sha256"] == rehearsal["sha256"][row["path"]]
            assert row["matches_owner_rehearsal_pin"] is True
    assert rep["verdict"]["all_inventory_patch_pins_match"] is True


def test_application_and_reversion_inventory_is_the_rehearsal_not_a_new_counterfactual():
    rep = er.build()
    readiness = json.loads((ROOT / er.READINESS).read_text())
    package = json.loads((ROOT / er.PACKAGE).read_text())
    inv = rep["I_patch_application_reversion_inventory"]["by_option"]
    for opt in er.OPTIONS:
        assert inv[opt]["forward_transcript"] == package["O_options"][opt]["forward"]
        assert inv[opt]["rollback_transcript"] == package["O_options"][opt]["rollback"]
        assert inv[opt]["verify_transcript"] == package["O_options"][opt]["verify"]
        assert inv[opt]["way_back_states"] == readiness["O_options"][opt]["way_back"]
        prefix = er.STATE_PREFIX[opt]
        assert set(inv[opt]["states"]) == {
            name for name in readiness["W_walk"]["states"] if name.startswith(prefix)
        }
    assert inv["P_patch"]["rollback_restores_the_rehearsed_work_tree"] is True
    assert inv["P_patch"]["rollback_restores_the_check_battery"] is False
    assert inv["G_adopt_gen3"]["rollback_restores_the_rehearsed_work_tree"] is True
    assert inv["G_adopt_gen3"]["rollback_restores_the_check_battery"] is False
    boundary = rep["I_patch_application_reversion_inventory"]["run_execute_boundary"]
    assert boundary["execute_controls"]["value"] == boundary["execute_controls_accepted"]["value"]
    assert boundary["execute_attacks"]["value"] == boundary["execute_attacks_refused"]["value"]
    assert boundary["run_attacks_refused"]["value"] < boundary["run_attacks"]["value"]
    for opt in er.OPTIONS:
        gui = inv[opt]["guarded_owner_interface"]
        assert gui["the_d162_run_command_is_not_the_copyable_execution_interface"] is True
        assert f"preflight --option {opt}" in gui["preflight_forward"]
        assert f"execute --option {opt}" in gui["execute_forward"]
    assert "--rollback" in inv["P_patch"]["guarded_owner_interface"]["execute_rollback"]
    assert "--rollback" in inv["G_adopt_gen3"]["guarded_owner_interface"]["execute_rollback"]
    assert inv["K_keep"]["guarded_owner_interface"]["execute_rollback"] is None


def test_guard_neutral_repair_plan_is_conditional_and_preserves_refusals():
    rep = er.build()
    rows = rep["R_guard_neutral_repair_plan"]["repairs"]
    assert len(rows) == 5
    assert rep["R_guard_neutral_repair_plan"]["none_is_applied_here"] is True
    assert rep["R_guard_neutral_repair_plan"]["all_repairs_guard_neutral_as_stated"] is True
    for row in rows:
        assert row["status"] == "planned_not_implemented"
        inv = row["guard_neutral_invariants"]
        assert inv["deletes_assertions"] is False
        assert inv["weakens_preflight_or_execute_refusals"] is False
        assert inv["rewrites_decision_history"] is False
        assert len(row["planned_repair"]) >= 3
    assert "GR5_battery_side_effect_isolation" in {x["id"] for x in rows}
    text = er.DOC.read_text()
    assert "Every row is conditional and unapplied" in text
    assert "no assertion deleted" in text


def test_missing_evidence_matrix_covers_every_readiness_limitation_exactly_once():
    rep = er.build()
    readiness = json.loads((ROOT / er.READINESS).read_text())
    needed = [r["evidence_item"] for r in rep["M_missing_evidence_matrix"]["rows"]]
    for text in readiness["not_measured"]:
        assert needed.count(text) == 1
    rows = rep["M_missing_evidence_matrix"]["rows"]
    assert len(rows) >= 20
    assert all(r["owner_decision_file_alone_creates_it"] is False for r in rows)
    assert rep["M_missing_evidence_matrix"]["rows_where_owner_file_alone_creates_it"] == []
    assert any("agent" in r["evidence_item"] and r["current_state"] in {"missing", "not_measured"}
               for r in rows)
    assert any(r["id"] == "ME01_owner_decision_file" and r["current_state"] == "missing" for r in rows)


def test_machine_checked_consequences_hold_and_resolve_to_committed_evidence():
    rep = er.build()
    rows = rep["C_machine_checked_consequences"]["rows"]
    assert [r["id"] for r in rows] == [
        "C01_no_owner_decision_exists",
        "C02_negative_result_is_preserved",
        "C03_implementation_is_not_guard_neutral",
        "C04_reversion_restores_tree_not_battery",
        "C05_generator_draft_is_not_the_priced_engine",
        "C06_agent_counterfactual_remains_unmeasured",
        "C07_scripted_transform_is_not_retroactive_fix",
        "C08_missing_evidence_is_not_created_by_the_owner_file",
        "C09_repair_plan_is_conditional_and_guard_neutral",
        "C10_execute_not_run_is_the_rehearsed_interface",
    ]
    assert all(r["value"] is True for r in rows)
    count = 0
    for ptr in er._walk_ptrs(rep):
        assert er._get(json.loads((ROOT / ptr["file"]).read_text()), ptr["path"]) == ptr["value"]
        count += 1
    assert count >= 25
    assert rep["verdict"]["all_consequence_rows_hold"] is True
    assert rep["verdict"]["implementation_is_guard_neutral"] is False
    assert rep["verdict"]["rollback_restores_the_rehearsed_work_tree"] is True
    assert rep["verdict"]["rollback_restores_the_check_battery"] is False


def test_tampered_report_or_decision_state_is_refused(monkeypatch, tmp_path):
    rep = er.build()
    bad = copy.deepcopy(rep)
    bad["verdict"]["negative_result_preserved"] = False
    p = tmp_path / "REPORT.json"
    p.write_text(er._canon(bad))
    monkeypatch.setattr(er, "REPORT", p)
    assert any("not what the script writes now" in x or "not the fresh build" in x for x in er.check())
    monkeypatch.setattr(er, "REPORT", ROOT / er.REPORT_REL)
    monkeypatch.setattr(er, "OWNER_DECISION", "docs/DECISIONS.md")
    assert any("owner decision exists" in x for x in er.check())


def test_script_writes_only_its_own_report_and_document():
    text = (ROOT / er.SCRIPT).read_text()
    assert text.count("REPORT.write_text") == 1
    assert text.count("DOC.write_text") == 1
    assert "OWNER_DECISION" in text
    forbidden = ["(ROOT / \"src\"", "Path(\"src\"", "tests /", "OWNER_DECISION).write_text"]
    assert not any(x in text for x in forbidden)
