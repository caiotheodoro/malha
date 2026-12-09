"""The wave-29 operator packet for STALE/OPEN with wave-16 receipts in the slot (D379).

The committed packet is compared byte for byte with what the program writes, and the
negative controls mutate a built packet only: no validation run, hosted fetch, receipt
write or close is performed here.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_ordering as ro
import w29_releaseordering_wave16_receipts_endgame as pk


@pytest.fixture(scope="module")
def rec():
    rec = pk.build()
    if not rec["pinned_state"]["commit_present"]:
        pytest.skip("the pinned wave-28 head is not in this clone")
    return rec


def test_the_committed_packet_is_what_the_script_writes(rec):
    lines: list[str] = []
    assert pk.check(out=lines.append) == 0, lines
    assert pk.problems(rec) == []


def test_the_pinned_head_is_stale_with_three_wave16_archive_copies_in_the_slot(rec):
    st = rec["pinned_state"]
    assert st["verdict_basis"] == "source_movement"
    assert st["slot_reading"]["all_are_stored_archive_byte_copies"] is True
    assert st["slot_reading"]["stored_waves"] == ["w16"]
    assert st["slot_reading"]["none_is_red_or_incomplete"] is True
    assert {r["path"] for r in st["slot_rows"]} == set(ro.ci.RECEIPTS)


def test_the_sequence_is_the_closing_order_and_the_ci_step_is_bound_to_the_slot_move(rec):
    assert [s["layer"] for s in rec["repair_sequence"]] == list(ro.LAYER_NAMES)
    for s_ in rec["repair_sequence"]:
        assert s_["effect"] == ro.STEP_EFFECTS[s_["layer"]]
        assert s_["does_not"] == ro.STEP_NON_EFFECTS[s_["layer"]]
    dep = rec["repair_sequence_slot_dependency"]
    assert dep["governed_by_move"] == "transfer_active_slot"
    assert dep["move_status"] == "not_lawful_now"


def test_no_choice_is_taken_and_blocked_choices_are_not_offered(rec):
    assert not any(rec["boundary"].values())
    offered = {c["id"] for c in rec["choices"] if c["available_now"]}
    assert offered == {"leave_ci_layer_open_and_report_it",
                       "integrate_source_and_restart_release_order",
                       "collect_exact_head_validation_without_slot_transfer"}
    for c in rec["choices"]:
        if c["available_now"]:
            assert not set(c["writes"]) & set(ro.ci.RECEIPTS)


def _set(rec, path, value):
    cur = rec
    for k in path[:-1]:
        cur = cur[k]
    cur[path[-1]] = value


@pytest.mark.parametrize("path,value,match", [
    (("boundary", "writes_or_transfers_a_receipt"), True, "boundary"),
    (("boundary", "makes_owner_or_release_decision"), True, "boundary"),
    (("repair_sequence", 4, "does_not"), "it closes the ordering", "non-effect"),
    (("repair_sequence", 0, "command"), "make ci-fetch", "closing order"),
    (("repair_sequence_slot_dependency", "move_status"), "lawful_now", "slot-transfer move"),
    (("choices", 4, "available_now"), True, "against its model status"),
    (("choices", 3, "available_now"), True, "against its model status"),
    (("choices", 2, "claim_forbidden"), "", "forbidden claim"),
    (("wave17_blocker", "worker_checkout_head_command_lawful"), True, "worker checkout"),
    (("pinned_state", "slot_reading", "stored_waves"), ["w17"], "wave-16"),
    (("pinned_state", "verdict_basis"), None, "source movement"),
])
def test_negative_controls(rec, path, value, match):
    bad = copy.deepcopy(rec)
    _set(bad, path, value)
    assert any(match in p for p in pk.problems(bad)), pk.problems(bad)
