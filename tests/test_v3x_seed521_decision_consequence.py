"""Seed-521 decision-consequence ledger: the generated artifact is current,
anchored to the committed evidence, preserves the negative result and decides
nothing. Focused, read-only tests; no world is built and no clone is made."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "v3x_seed521_decision_consequence"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


dc = _load()


def test_read_only_check_passes_on_the_committed_files():
    assert dc.check() == []


def test_committed_report_and_rendering_are_exactly_what_the_script_writes():
    rep = dc.build()
    assert dc.REPORT.read_text() == dc._canon(rep)
    assert dc.DOC.read_text() == dc.render(rep)
    assert rep["_schema"] == dc.SCHEMA
    assert rep["lane"] == "seed521-decision-consequence-science"


def test_nothing_is_adopted_decided_or_applied():
    rep = dc.build()
    assert rep["no_adoption_decision"] is True
    assert rep["verdict"]["no_adoption_decision"] is True
    assert rep["owner_packet"]["decision_file"]["exists"] is False
    assert not (ROOT / dc.OWNER_DECISION).exists()
    assert not (ROOT / dc.DRAFT_GATE).exists()
    assert "not an adoption decision" in dc.DOC.read_text()


def test_every_evidence_pointer_is_the_value_of_the_file_it_names():
    rep = dc.build()
    seen = 0
    for row in rep["mechanism"]["chain"]:
        for ptr in row["evidence"]:
            assert dc._get(json.loads((ROOT / ptr["file"]).read_text()), ptr["path"]) == ptr["value"]
            seen += 1
    for ptr in rep["negative_result_preservation"]["evidence"]:
        assert dc._get(json.loads((ROOT / ptr["file"]).read_text()), ptr["path"]) == ptr["value"]
        seen += 1
    for row in rep["counterfactuals"]["option_consequences"].values():
        for ptr in row["evidence"]:
            assert dc._get(json.loads((ROOT / ptr["file"]).read_text()), ptr["path"]) == ptr["value"]
            seen += 1
    assert seen >= 30


def test_negative_result_preservation_is_computed_not_asserted():
    rep = dc.build()
    remediation = json.loads((ROOT / dc.REMEDIATION).read_text())
    blast = json.loads((ROOT / dc.BLAST).read_text())
    adoption = json.loads((ROOT / dc.ADOPTION).read_text())
    postanchor = json.loads((ROOT / dc.ADOPTION_POSTANCHOR).read_text())
    package = json.loads((ROOT / dc.PACKAGE).read_text())
    expected = (
        remediation["overall"]["negative_result_stands"] is True
        and remediation["overall"]["honest_retroactive_fixes"] == []
        and blast["verdict"]["negative_result_stands"] is True
        and blast["verdict"]["row_transform"] == "not_a_retroactive_fix"
        and adoption["decision_by_rule"]["retroactive_use"]["verdict"] == "reject"
        and postanchor["decision_by_rule"]["retroactive_use"]["verdict"] == "reject"
        and adoption["decision_by_rule"]["src_adoption_now"]["verdict"] == "defer"
        and package["artifact_of_record"]["replaced_here"] is False
        and package["adopted_here"] == []
    )
    assert rep["negative_result_preservation"]["preserved"] is expected
    assert rep["verdict"]["negative_result_preserved"] is expected


def test_mechanism_links_cover_the_payload_the_instruction_and_the_engine_gap():
    rep = dc.build()
    ids = [x["id"] for x in rep["mechanism"]["chain"]]
    assert ids == [
        "M1_the_failure_is_reproduced_by_the_frozen_tree",
        "M2_the_engine_level_payload_is_localized_to_two_registered_worlds",
        "M3_the_scripted_transform_is_mechanically_exact_but_not_a_retroactive_fix",
        "M4_the_agent_counterfactual_is_not_identified_because_the_instruction_changes",
        "M5_the_two_brackets_have_different_registered_consequences",
        "M6_the_generator_draft_engine_is_not_the_priced_engine",
    ]
    assert rep["mechanism"]["conditions"]["T4_the_agent_reads_the_same_instruction"] is False
    assert rep["verdict"]["d198_prices_transfer_exactly_to_g_adopt_gen3"] is False
    for row in rep["mechanism"]["moved_worlds"].values():
        assert row["payload_is_one_finding_and_the_same_for_every_arm"] is True
        assert all(x is False for x in row["instruction_is_byte_equal_by_env"].values())


def test_counterfactual_movement_is_the_committed_h1_bracket_movement():
    rep = dc.build()
    movers = rep["counterfactuals"]["decision_fields_that_move"]
    assert len(movers) == 1
    row = movers[0]
    assert row["hypothesis"] == "H1"
    assert row["scenario"] == "S1_scripted_rows_only"
    assert row["decision_fields_that_move"] == {
        "bca_decision": {"S0_committed": "supported_direction", "S1_scripted_rows_only": "not_resolved"}
    }
    text = dc.DOC.read_text()
    assert "not producible by one engine" in text
    assert "not an agent rerun" in text


def test_world_changing_candidates_keep_agent_rerun_cost_visible():
    rep = dc.build()
    candidates = rep["counterfactuals"]["world_changing_candidates"]
    assert set(candidates) >= {
        "C1a_agg_rule_in_the_oracle_only",
        "C2_injector_analytic_rows_only",
        "C3_cutoff_pick_on_a_side_stream",
        "C4_per_class_streams",
        "C5_per_class_streams_and_agg_rule",
        "C6_relocate_break_transform",
        "K0_frozen",
    }
    assert all(row["retroactive_verdict"] == "not_a_retroactive_fix" for row in candidates.values())
    assert candidates["C4_per_class_streams"]["agent_episodes_that_would_be_new_provider_runs"] > 0
    assert candidates["K0_frozen"]["agent_episodes_that_would_be_new_provider_runs"] == 0


def test_implementation_readiness_preserves_non_guard_neutral_consequences():
    rep = dc.build()
    readiness = rep["implementation_readiness"]
    assert readiness["implementation_is_guard_neutral"] is False
    assert readiness["rollback_restores_the_work_tree"] is True
    assert readiness["rollback_restores_the_battery"] is False
    assert readiness["a_superseding_decision_can_be_executed"] is True
    false_ids = {x["id"] for x in readiness["readings_that_do_not_hold"]}
    assert false_ids == {
        "R2_a_valid_decision_alone_moves_no_check",
        "R5_every_rollback_restores_the_battery",
        "R6_a_decision_taken_back_reads_as_no_decision",
        "R8_the_drafted_engine_adds_the_priced_payload_and_nothing_else",
        "R9_no_battery_entry_writes_the_work_tree",
    }
    for opt, row in readiness["by_option"].items():
        assert row["decision_alone_is_guard_neutral"] is False, opt
        assert row["execution_is_guard_neutral"] is False, opt
        assert row["forward_transcript"] == json.loads((ROOT / dc.PACKAGE).read_text())["O_options"][opt]["forward"]
    assert readiness["by_option"]["G_adopt_gen3"]["touches_src_once_carried_out"] is True
    assert readiness["by_option"]["G_adopt_gen3"]["reverse_apply_is_a_clean_rollback"] is False


def test_option_consequences_distinguish_decision_from_evidence_creation():
    rep = dc.build()
    rows = rep["counterfactuals"]["option_consequences"]
    assert set(rows) == {"K_keep", "P_patch", "G_adopt_gen3", "W_withdraw"}
    assert "not a recommendation" in dc.DOC.read_text()
    assert any("registration naming disjoint seeds" in x for x in rows["G_adopt_gen3"]["what_the_decision_file_alone_does_not_create"])
    gaps = rows["G_adopt_gen3"]["precondition_evidence_gaps_the_file_does_not_create"]
    assert {x["precondition"] for x in gaps} == {
        "P2_registration_naming_disjoint_seeds",
        "P3_noisy_scans_gated",
        "P4_an_agent_measured_on_a_draft_world",
    }
    assert all(x["holds_now"] is False for x in gaps)
    assert rows["P_patch"]["evidence"][0]["value"] is True
    assert rows["P_patch"]["evidence"][1]["value"] == []
    assert all(rows["W_withdraw"]["evidence"][0]["value"].values())


def test_owner_packet_is_exact_and_self_referential_outputs_are_not_pinned_inside_themselves():
    rep = dc.build()
    artifacts = rep["owner_packet"]["artifacts"]
    assert rep["owner_packet"]["artifact_packet_complete_before_this_lane_s_outputs"] is True
    assert rep["owner_packet"]["artifact_packet_pins_current"] is True
    assert rep["verdict"]["artifact_packet_pins_current"] is True
    assert any(row["path"] == dc.OWNER_DECISION and row["exists"] is False for row in artifacts)
    package = json.loads((ROOT / dc.PACKAGE).read_text())
    pinned_rows = [row for row in artifacts if "owner_package_pin_sha256" in row]
    assert {row["path"] for row in pinned_rows} == set(package["sha256"])
    assert all(row["matches_owner_package_pin"] is True for row in pinned_rows)
    assert "scripts/v3x_seed521_owner_rehearsal.py" in {row["path"] for row in artifacts}
    for row in artifacts:
        if row.get("self_generated"):
            assert "sha256" not in row
            assert "exists" not in row
            assert "not pinned inside" in row["hashing"]
        elif row["expected"] == "present":
            assert row["exists"] is True, row["path"]
            assert len(row["sha256"]) == 64
    assert rep["owner_packet"]["decision_file"]["template_command"].startswith(
        "uv run python scripts/v3x_seed521_owner_package.py decision-template")


def test_a_tampered_report_or_decision_state_is_refused(monkeypatch, tmp_path):
    rep = dc.build()
    bad = copy.deepcopy(rep)
    bad["negative_result_preservation"]["preserved"] = False
    p = tmp_path / "REPORT.json"
    p.write_text(dc._canon(bad))
    monkeypatch.setattr(dc, "REPORT", p)
    assert any("not what the script writes now" in x for x in dc.check())
    monkeypatch.setattr(dc, "REPORT", ROOT / dc.REPORT_REL)
    monkeypatch.setattr(dc, "OWNER_DECISION", "docs/DECISIONS.md")
    assert any("owner decision" in x or "pre-decision report is stale" in x for x in dc.check())


def test_script_has_no_frozen_write_and_the_document_keeps_the_boundary_visible():
    text = (ROOT / dc.SCRIPT).read_text()
    assert "REPORT.write_text" in text and "DOC.write_text" in text
    frozen_part = text.split("def build()")[1]
    assert '(ROOT / "src"' not in frozen_part
    assert "OWNER_DECISION].write_text" not in text
    doc = dc.DOC.read_text()
    assert "The negative result stays visible" in doc
    assert "It does not tell the person which file to write" in doc
    assert "No owner decision is written here" in doc
