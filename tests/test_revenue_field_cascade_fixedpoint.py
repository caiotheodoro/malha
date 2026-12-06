"""Lane revenue-field-generated-cascade-fixedpoint: the regeneration runner is
bound to the cascade detector and its committed run record is honest evidence.

These checks read the committed record; they do not rerun the artifact builders.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _load():
    key = "_malha_revenue_field_cascade_fixedpoint"
    if key in sys.modules:
        return sys.modules[key]
    spec = importlib.util.spec_from_file_location(
        key, REPO / "scripts/revenue_field_cascade_fixedpoint.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


F = _load()


def _rep() -> dict:
    return json.loads((REPO / F.OUT).read_text())


def test_the_committed_fixedpoint_record_is_the_repair_evidence():
    rep = _rep()
    assert rep["_schema"] == F.SCHEMA
    assert rep["decision"] == F.DECISION
    assert rep["lane"] == F.LANE
    assert rep["fixed_point_reached"] is True
    assert rep["stopped_reason"] is None
    assert rep["cascade_builder_invoked"] is True
    assert rep["final_cascade_check_problem_count"] == 0
    assert rep["final_cascade_check_problems"] == []
    assert rep["not_validation"] is True
    assert rep["no_owner_decision_written"] is True
    assert rep["no_patch_applied_to_this_tree"] is True
    assert rep["no_network_or_provider_called"] is True


def test_every_builder_invocation_is_canonical_successful_and_in_detector_order():
    rep = _rep()
    rounds = {row["round"]: row for row in rep["rounds"]}
    by_round: dict[int, list[dict]] = {}
    for row in rep["builder_invocations"]:
        assert row["command"] == ["make", row["target"]]
        assert row["exit_code"] == 0
        assert row["output_bytes_committed"] is False
        if row["target"] != F.CASCADE_TARGET:
            by_round.setdefault(row["round"], []).append(row)
    for round_number, rows in by_round.items():
        planned = rounds[round_number]["rebuild_order"]
        assert [r["stage"] for r in rows] == planned
        positions = {stage: i for i, stage in enumerate(rounds[round_number]["dependency_order"])}
        assert [positions[r["stage"]] for r in rows] == sorted(
            positions[r["stage"]] for r in rows)
    assert rep["rounds"][-1]["rebuild_order"] == []


def test_the_run_record_carries_no_pin_material():
    body = json.dumps(_rep(), sort_keys=True)
    assert not re.findall(r"[0-9a-f]{12,}", body)


def test_the_runner_cannot_be_mistaken_for_a_hash_repair_or_validation():
    source = (REPO / "scripts/revenue_field_cascade_fixedpoint.py").read_text()
    assert "canonical Makefile builder target" in source
    assert "never writes a watched artifact directly" in source
    assert "not broad validation" in source
    # The only generated path the module writes is its own run record.
    assert "out.write_text" in source
    assert "results/revenue_field_execution/execution.json" not in source
    assert "results/revenue_field_rehearsal/rehearsal.json" not in source
    assert "results/revenue_field_deepening/deepening.json" not in source
