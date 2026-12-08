"""The pinned wave-17 closed-wave lane-check experiment non-applicability record (D253)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, key: str):
    spec = importlib.util.spec_from_file_location(key, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)
    return mod


cd = _load("scripts/lane_closedwave_debt.py", "_test_lane_closedwave_debt")
lt = _load("scripts/lane_check_tier.py", "_test_lane_closedwave_debt_tier")


def test_the_committed_non_applicability_record_is_what_the_script_writes_from_the_pin():
    rec = cd.build(ROOT)
    written = {rel: (ROOT / rel).read_text() for rel in cd.outputs(rec)}
    assert cd.problems_for(rec, written) == []


def test_the_make_target_is_the_actual_script_check_not_shorthand_for_another_command():
    cmds, why = lt.recipe("lane-closedwave-debt-check", lt.SG.make_targets(ROOT))
    assert why is None
    assert cmds == [["scripts/lane_closedwave_debt.py", "check"]]


def test_the_record_proves_non_applicability_without_turning_it_into_experiment_evidence():
    rec = json.loads((ROOT / cd.OUT_JSON).read_text())
    closure = rec["wave17_closure_at_pin"]
    assert closure["terminal_event"] == "pushed_head_entry"
    assert closure["receipts_closed_events"] == 0
    assert not closure["closing_record_present"]
    assert not closure["closed_wave_pair_available_at_pin"]
    assert rec["reading"]["kind"] == "principled_non_applicability"
    # the pinned rows are history at the wave-17 integrated head: at that commit both
    # targets were worker-only and no experiment of the current entry-program bytes
    # existed. That pinned state does not move with later placements.
    for target in ("slot-handover-rehearsal-check", "revenue-field-cascade-check"):
        row = next(t for t in rec["targets"] if t["target"] == target)
        assert row["conclusion"] == "no_current_byte_closed_wave_experiment_at_pin"
        assert row["applicable_holds_at_both_at_pin"] == []
        old = [r for r in row["committed_experiment_rows_at_pin"] if r["verdict"] == "holds_at_both"]
        assert old and all(not r["applicable_to_pin_entry_bytes"] for r in old)
        assert any("entry_program_blob_differs" in r["not_applicable_because"] for r in old)
    # no false promotion: the live placements diverge exactly as the coverage evidence does.
    # slot-handover-rehearsal-check is run by no tier and no suite test: it stays worker-only,
    # waiting for a closed-head experiment of current bytes.
    tier_row = next(r for r in lt.TABLE if r["target"] == "slot-handover-rehearsal-check")
    assert tier_row["placement"] == lt.WORKER and tier_row["wanted"] == lt.CLOSED
    assert lt.WORKER_JUSTIFICATIONS["slot-handover-rehearsal-check"]["kind"] == lt.AWAITING_CLOSED_EXPERIMENT
    # revenue-field-cascade-check is byte-checked by the suite on the committed tree (D313):
    # the make target runs `scripts/revenue_field_execution_deepening.py cascade-check` and the
    # named suite test asserts the same module's check_cascade() is clean, so the suite placement
    # is aggregate coverage of the same check, not a substitute and not experiment evidence.
    tier_row = next(r for r in lt.TABLE if r["target"] == "revenue-field-cascade-check")
    assert tier_row["placement"] == lt.SUITE and tier_row["wanted"] is None
    assert tier_row["test"] == ("tests/test_revenue_field_execution_deepening.py"
                                "::test_the_cascade_report_is_what_the_script_writes_now")
    cmds, why = lt.recipe("revenue-field-cascade-check", lt.SG.make_targets(ROOT))
    assert why is None
    assert cmds == [["scripts/revenue_field_execution_deepening.py", "cascade-check"]]
    src = (ROOT / "tests/test_revenue_field_execution_deepening.py").read_text()
    assert "def test_the_cascade_report_is_what_the_script_writes_now" in src
    assert "check_cascade()" in src  # the suite test and the make target are one check
    # the false-promotion control survives the reclassification: suite coverage is not the
    # closed-head tier. Only a holds_at_both experiment of current bytes opens that tier,
    # and the check is not in it; nor does a worker-only justification await one for it.
    assert tier_row["placement"] != lt.CLOSED
    assert "revenue-field-cascade-check" not in lt.WORKER_JUSTIFICATIONS
    refusal = rec["reading"]["false_promotion_refused"]
    assert "this record promotes neither target" in refusal
    assert "Later suite placement may rest on independent suite coverage" in refusal
    assert "closed-head-tier placement still requires" in refusal


def test_a_changed_or_false_record_is_refused():
    rec = cd.build(ROOT)
    written = {rel: (ROOT / rel).read_text() for rel in cd.outputs(rec)}
    missing = dict(written, **{cd.OUT_MD: None})
    assert any(cd.OUT_MD in b for b in cd.problems_for(rec, missing))
    false = json.loads(json.dumps(rec))
    false["targets"][0]["applicable_holds_at_both_at_pin"] = ["experiment_x"]
    false["targets"][0]["conclusion"] = "current_byte_closed_wave_experiment_exists_at_pin"
    bad = cd.problems_for(false, written)
    assert any("non-applicability record is false" in b or "non-applicability conclusion" in b for b in bad)
