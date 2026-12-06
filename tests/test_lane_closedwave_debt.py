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
    for target in ("slot-handover-rehearsal-check", "revenue-field-cascade-check"):
        row = next(t for t in rec["targets"] if t["target"] == target)
        assert row["conclusion"] == "no_current_byte_closed_wave_experiment_at_pin"
        assert row["applicable_holds_at_both_at_pin"] == []
        old = [r for r in row["committed_experiment_rows_at_pin"] if r["verdict"] == "holds_at_both"]
        assert old and all(not r["applicable_to_pin_entry_bytes"] for r in old)
        assert any("entry_program_blob_differs" in r["not_applicable_because"] for r in old)
        # no false promotion: the lane-tier table still leaves the check worker-only,
        # waiting for a closed-head experiment of current bytes
        tier_row = next(r for r in lt.TABLE if r["target"] == target)
        assert tier_row["placement"] == lt.WORKER and tier_row["wanted"] == lt.CLOSED
        assert lt.WORKER_JUSTIFICATIONS[target]["kind"] == lt.AWAITING_CLOSED_EXPERIMENT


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
