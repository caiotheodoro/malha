"""D380: three owner decision packets read from committed bytes.

The tests read committed generated evidence and mutate copies in memory only. They
make no owner decision, create no label or attestation, contact no network, read no
credential and upload or publish nothing.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import w29_owner_decision_packets as dp

REPORT = json.loads((ROOT / dp.REPORT_REL).read_text())
DOC = (ROOT / dp.DOC_REL).read_text()
FP, PUB, EXT = REPORT["packets"]


def core() -> dict:
    return {k: v for k, v in copy.deepcopy(REPORT).items() if k != "negative_controls"}


def test_committed_packets_are_current_and_valid():
    generated = dp.files()
    assert generated[dp.REPORT_REL] == (ROOT / dp.REPORT_REL).read_text()
    assert generated[dp.DOC_REL] == DOC
    assert generated[dp.README_REL] == (ROOT / dp.README_REL).read_text()
    assert dp.validate_report(REPORT) == []
    assert dp.verify() == []
    assert REPORT["decision"] == "D380"
    assert REPORT["status"] == dp.STATUS
    assert tuple(p["id"] for p in REPORT["packets"]) == dp.PACKET_IDS


def test_no_option_is_selected_or_recommended_and_none_is_invented():
    for packet in REPORT["packets"]:
        opts = packet["options_recorded_upstream"]
        assert opts["selected"] is None and opts["recommended"] is None
    pre = json.loads((ROOT / dp.PRECONDITIONS).read_text())
    assert FP["options_recorded_upstream"]["options"] == dp.upstream_options(pre, "human_fp_adjudication")
    assert PUB["options_recorded_upstream"]["options"] == dp.upstream_options(pre, "huggingface_upload")
    assert EXT["options_recorded_upstream"]["options"] == []


def test_every_pin_is_the_bytes_of_the_tree():
    rows = [r for p in REPORT["packets"] for r in p["primary_evidence"]]
    rows += FP["what_a_decision_is_about"]["issued_files"]["rows"]
    rows += PUB["current_state"]["receipt_slots"]["rows"]
    rows += EXT["current_state"]["container_receipts_in_this_tree"]["rows"]
    assert len(rows) > 40
    for row in rows:
        assert dp.pin(row["path"]) == {k: row[k] for k in ("path", "sha256", "bytes")}


def test_fp_packet_is_the_undecided_state_and_copies_no_review_data():
    assert not (ROOT / dp.FP_DECISION).exists()
    template = json.loads((ROOT / dp.FP_TEMPLATE).read_text())
    assert FP["owner_template"]["null_fields"] == dp.null_leaves(template)
    assert FP["current_state"]["stage"]["waits_on"] == "owner"
    audit = json.loads((ROOT / dp.FP_AUDIT).read_text())
    for key in ("n_sampled", "n_reliability", "n_strata"):
        assert FP["what_a_decision_is_about"]["sample"][key] == audit["sampling"][key]
    conseq = json.loads((ROOT / dp.FP_CONSEQ).read_text())
    assert FP["consequence_boundary"]["registered_h5"] == conseq["registered_h5"]
    assert FP["consequence_boundary"]["computed_here"] is False
    # the key and the sheets are pinned by hash only; no row of either is carried
    text = dp.canon(FP)
    for rel in (f"{dp.FP}/sheets/key.csv", f"{dp.FP}/sheets/sheet_primary.csv"):
        first_data_line = (ROOT / rel).read_text().splitlines()[1]
        assert first_data_line not in text


def test_publication_packet_copies_no_release_verdict_and_records_no_upload():
    state = PUB["current_state"]
    assert state["release_verdict"] == {
        "authority": "make release-order", "copied_here": False,
        "why": "the verdict is about HEAD; a copy would be stale at the next commit",
    }
    assert not (ROOT / dp.HF_RECEIPT).exists()
    pkg = json.loads((ROOT / dp.PUB_PACKAGE).read_text())
    assert state["publication_state"]["huggingface_uploaded"] is pkg["publication_state"]["huggingface_uploaded"] is False
    assert [r["id"] for r in PUB["rollback"]["rows"]] == [r["id"] for r in pkg["rollback_consequence_matrix"]["rows"]]
    for row in state["receipt_slots"]["rows"]:
        slot = (ROOT / row["path"]).read_bytes()
        assert row["bytes_equal_archive"] is (slot == (ROOT / row["archive_path"]).read_bytes())
        assert row["names_commit"] == json.loads(slot)["commit"]


def test_replication_inventory_is_the_tracked_receipts_and_counts_none_as_external():
    inv = EXT["current_state"]["container_receipts_in_this_tree"]
    assert [r["path"] for r in inv["rows"]] == dp.tracked(dp.RECEIPT_GLOB)
    assert inv["rows_with_external_runner_kind"] == []
    for row in inv["rows"]:
        obj = json.loads((ROOT / row["path"]).read_text())
        assert row["runner_kind"] == obj["runner"]["kind"]
        assert row["git_commit"] == obj["git_commit"]
        assert row["runner_kind"] not in dp.EXTERNAL_RUNNER_KINDS
    end = json.loads((ROOT / dp.ENDGAME).read_text())
    absent = [e["id"] for e in end["exact_negative_state"]["entries"] if e["exact_state"] == "absent"]
    assert [o["id"] for o in EXT["open"]][: len(absent)] == absent


@pytest.mark.parametrize("name", sorted(dp.MUTATIONS))
def test_each_overclaim_mutation_is_rejected(name):
    mutated = core()
    assert dp.validate_core(mutated) == []
    dp.MUTATIONS[name](mutated)
    assert dp.validate_core(mutated) != []
    assert {c["id"]: c["rejected"] for c in REPORT["negative_controls"]}[name] is True


def test_missing_or_unrejected_control_fails_the_report():
    broken = copy.deepcopy(REPORT)
    broken["negative_controls"][0]["rejected"] = False
    assert dp.validate_report(broken) != []
    broken = copy.deepcopy(REPORT)
    broken["negative_controls"].pop()
    assert dp.validate_report(broken) != []


def test_no_credential_shape_and_no_home_path_in_the_artifacts():
    for text in (dp.canon(REPORT), DOC):
        assert not dp.SECRET_SHAPE.search(text)
        assert "/home/" not in text and "/Users/" not in text
