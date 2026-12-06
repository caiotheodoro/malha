"""Owner operator evidence packet: exact, current, externally honest and undecided."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "owner_operator_evidence_packet"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


op = _load()
od = op.od


def test_read_only_check_and_verify_pass_on_committed_files():
    assert op.check() == []
    assert op.verify() == []


def test_committed_packet_and_markdown_are_exactly_what_the_script_writes():
    packet = op.build()
    assert op.PACKET.read_text() == op.canon(packet)
    assert op.DOC.read_text() == op.render(packet)
    assert packet["_schema"] == op.SCHEMA
    assert packet["lane"] == "owner-decision-external-evidence-dossier"
    assert packet["decision"] == "D270"
    assert packet["input_dossier"]["canonical_sha256"] == op.sha_text(od.canon(od.build()))


def test_every_item_carries_exact_decision_consequence_hash_rollback_and_envelope_evidence():
    packet = op.build()
    assert packet["owner_items_in_order"] == od.ITEM_ORDER
    assert set(packet["items"]) == set(od.ITEM_ORDER)
    dossier = od.build()
    for item_id in od.ITEM_ORDER:
        item = packet["items"][item_id]
        source = dossier["owner_items"][item_id]
        assert item["exact_owner_question"] == source["owner_item"]
        assert item["not_decided"] is True
        assert item["exact_decision_space"] == source["decision_space"]
        assert item["consequences_if_chosen"] == source["consequences"]
        assert item["rollback"] == source["rollback"]
        assert item["execution_envelope"]["pre_execution_commands"] == source["pre_execution_commands"]
        assert item["execution_envelope"]["execution_commands"] == source["execution_commands"]
        assert item["execution_envelope"]["verification_commands"] == source["verification_commands"]
        assert item["evidence_hash_manifest"]["stable_byte_pinned"]
        assert item["human_attestations_required"]
        assert item["external_evidence_slots"]
    assert packet["verdict"]["all_items_have_exact_decision_consequences_hashes_rollback"] is True
    assert packet["verdict"]["no_owner_decision_made_by_this_lane"] is True


def test_stable_hashes_are_current_and_volatile_rows_are_not_byte_pinned():
    packet = op.build()
    stable_count = 0
    volatile_count = 0
    for item_id, item in packet["items"].items():
        manifest = item["evidence_hash_manifest"]
        for row in manifest["stable_byte_pinned"]:
            path = ROOT / row["path"]
            assert path.is_file(), (item_id, row["path"])
            assert row["sha256"] == od.sha_path(path), (item_id, row["path"])
            assert row["bytes"] == path.stat().st_size, (item_id, row["path"])
            stable_count += 1
        for row in manifest["volatile_not_byte_pinned"]:
            assert row["pinning"] == "not_byte_pinned", (item_id, row["path"])
            assert "sha256" not in row and "bytes" not in row, (item_id, row["path"])
            volatile_count += 1
        assert manifest["unclassified_not_byte_pinned"] == []
    assert stable_count >= 80
    assert volatile_count >= len(od.VOLATILE_DEPENDENCIES)


def test_attestation_register_is_human_only_unsupplied_and_covers_every_item():
    packet = op.build()
    rows = packet["human_attestation_register"]
    assert len({row["id"] for row in rows}) == len(rows)
    covered = {item for row in rows for item in row["applies_to"]}
    assert set(od.ITEM_ORDER) <= covered
    for row in rows:
        assert row["status"] == "required_not_supplied"
        assert row["captured_evidence"] == {"state": "absent_not_executed"}
        assert "never this repository's automation" in row["who_must_attest"]
        assert row["statement_to_be_attested"]
        assert row["evidence_to_retain"]
        assert row["forbidden_substitutes"]
    hf = next(row for row in rows if row["id"] == "hf_account_and_token_scope")
    assert any("token value" in x for x in hf["forbidden_substitutes"])
    fp = next(row for row in rows if row["id"] == "fp_rater_independence_and_identity")
    assert any("judge output" in x for x in fp["forbidden_substitutes"])


def test_external_evidence_slots_are_unfilled_redacted_and_cover_every_item():
    packet = op.build()
    rows = packet["external_evidence_slots"]
    assert len({row["id"] for row in rows}) == len(rows)
    assert {row["owner_item"] for row in rows} == set(od.ITEM_ORDER)
    for row in rows:
        assert row["status"] == "unfilled_no_execution"
        assert row["captured_evidence"] == {"state": "absent_not_executed"}
        assert row["minimum_contents"]
        assert "sha" in row["hash_rule"].lower() or "hash" in row["hash_rule"].lower()
        assert "credential" in row["redaction_rule"]
    for expected in (
        "prereg_remote_after",
        "hf_postpublish_roundtrip",
        "arxiv_submission_confirmation",
        "fp_returned_csv_and_validation",
        "seed521_execution_or_refusal_receipt",
        "guarded_close_closure_record",
    ):
        assert expected in {row["id"] for row in rows}


def test_validate_refuses_decision_filled_attestation_or_claimed_evidence():
    packet = op.build()
    bad = copy.deepcopy(packet)
    bad["items"]["seed521_choice"]["not_decided"] = False
    assert any("seed521_choice" in e and "not_decided" in e for e in op.validate_packet(bad))

    bad = copy.deepcopy(packet)
    bad["human_attestation_register"][0]["status"] = "supplied"
    assert any("no longer unsupplied" in e for e in op.validate_packet(bad))

    bad = copy.deepcopy(packet)
    bad["external_evidence_slots"][0]["captured_evidence"] = {"state": "captured", "sha256": "0" * 64}
    assert any("claims captured evidence" in e for e in op.validate_packet(bad))


def test_validate_refuses_stale_or_volatile_hash_tampering():
    packet = op.build()
    bad = copy.deepcopy(packet)
    row = bad["items"]["prereg_v3_push"]["evidence_hash_manifest"]["stable_byte_pinned"][0]
    row["sha256"] = "0" * 64
    assert any("hash does not match" in e for e in op.validate_packet(bad))

    bad = copy.deepcopy(packet)
    volatile_rows = bad["items"]["huggingface_upload"]["evidence_hash_manifest"]["volatile_not_byte_pinned"]
    volatile_rows[0]["sha256"] = "0" * 64
    assert any("volatile evidence" in e and "byte pin" in e for e in op.validate_packet(bad))

    plan = json.loads((ROOT / od.HF_PLAN).read_text())
    volatile_command = next(step["command"] for step in plan["steps"] if step.get("command"))
    bad = copy.deepcopy(packet)
    bad["items"]["huggingface_upload"]["consequences_if_chosen"]["copied volatile command"] = volatile_command
    assert any("volatile transcription" in e for e in op.validate_packet(bad))


def test_script_has_no_execution_or_secret_capture_path():
    text = (ROOT / op.SCRIPT).read_text()
    for forbidden in (
        "subprocess.run",
        "subprocess.Popen",
        "requests.",
        "urllib.request",
        "OWNER_DECISION.json\", \"w\"",
        "hf upload caiotheodoro",
    ):
        assert forbidden not in text
    assert "writes no\nowner decision file" in text
    assert "captures no external evidence" in text
    assert "It makes none of the decisions" in op.DOC.read_text()
