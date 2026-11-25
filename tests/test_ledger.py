"""Trust Ledger tests — hash-chain integrity, determinism, fail-closed
citation verification, deduplication. Phase 1 gate per docs/V2_PLAN.md."""

import copy
import json

import pytest

from malha.forge.generator import build_world, emit
from malha.ledger import TrustLedger, digest_visible_files, is_duplicate, verify_flag
from malha.ledger.schema import canonical_json


@pytest.fixture()
def world(tmp_path):
    w = build_world(42, defect_classes=["unrecorded_nfe"])
    d = tmp_path / "w"
    emit(w, d)
    return d


def _genesis_ledger(world_dir):
    led = TrustLedger()
    files = sorted(p.relative_to(world_dir).as_posix()
                   for p in world_dir.rglob("*")
                   if p.is_file() and "truth" not in p.parts and p.name != "defects.json")
    led.genesis(digest_visible_files(world_dir, files))
    return led


def test_hash_chain_integrity(world):
    led = _genesis_ledger(world)
    led.commit_baseline([{"rule_id": "X", "record": "C100", "key": "000001",
                          "defect_class": "unrecorded_nfe"}])
    assert led.verify_chain()
    # mutate one byte of a prior entry payload — chain must fail
    corrupted = copy.deepcopy(led)
    corrupted.entries[1].payload["key"] = "000002"
    assert not corrupted.verify_chain()
    # mutating the hash itself must fail too
    corrupted2 = copy.deepcopy(led)
    corrupted2.entries[1].entry_hash = "f" * 64
    assert not corrupted2.verify_chain()


def test_genesis_is_first_and_sorted(world):
    led = _genesis_ledger(world)
    assert led.entries[0].kind == "genesis"
    assert led.entries[0].prev_hash == "0" * 64
    paths = [a["rel_path"] for a in led.entries[0].payload["artifacts"]]
    assert paths == sorted(paths)
    assert "truth/postings.jsonl" not in paths
    assert "defects.json" not in paths
    assert "ecd.txt" in paths


def test_determinism_identical_action_sequence(world):
    def run():
        led = _genesis_ledger(world)
        led.commit_baseline([{"rule_id": "MALHA-DOC-POST", "record": "C100",
                              "key": "000003", "defect_class": "unrecorded_nfe"}])
        r = led.mint_receipt("sql_query", "SELECT num_doc FROM efd_c100",
                             ["efd_contrib.txt"],
                             [{"num_doc": "000001"}, {"num_doc": "000002"}],
                             observed_records=[{"file": "efd_contrib.txt",
                                                "record": "C100", "key": "000001"}])
        led.commit_agent_finding({"defect_class": "unrecorded_nfe",
                                  "citations": [{"file": "efd_contrib.txt",
                                                 "record": "C100", "key": "000003"}]},
                                 [r.receipt_id])
        led.seal()
        return led.to_jsonl(), led.root_hash
    a1, h1 = run()
    a2, h2 = run()
    assert a1 == a2
    assert h1 == h2


def test_canonical_json_stable():
    a = canonical_json({"b": 1, "a": [2, 3], "x": "ãé"})
    b = canonical_json({"x": "ãé", "a": [2, 3], "b": 1})
    assert a == b


def test_fail_closed_rejects_hallucination(world):
    led = _genesis_ledger(world)
    # no receipts at all
    ok, reason = verify_flag(led, "expense_personal_mixed",
                             [{"file": "ecd.txt", "record": "I250", "key": "000010"}],
                             [])
    assert not ok and "UNBACKED_CITATION" in reason
    # mint a receipt that does NOT contain the cited key
    r = led.mint_receipt("sql_query", "SELECT num_lcto FROM ecd_i250 LIMIT 1",
                         ["ecd.txt"], [{"num_lcto": "000001", "hist": "Venda"}],
                         observed_records=[{"file": "ecd.txt", "record": "I250",
                                            "key": "000001"}])
    ok, reason = verify_flag(led, "expense_personal_mixed",
                             [{"file": "ecd.txt", "record": "I250", "key": "000099"}],
                             [r.receipt_id])
    assert not ok and "record=I250" in reason
    # fabricated receipt id
    ok, reason = verify_flag(led, "expense_personal_mixed",
                             [{"file": "ecd.txt", "record": "I250", "key": "000001"}],
                             ["rcpt_9999"])
    assert not ok and "do not exist" in reason
    # correct key passes
    ok, _ = verify_flag(led, "expense_personal_mixed",
                        [{"file": "ecd.txt", "record": "I250", "key": "000001"}],
                        [r.receipt_id])
    assert ok


def test_token_fallback_backs_cross_file_citation(world):
    """The same num_doc surfaces in postings and ECD with different record
    labels — a receipt over postings backs an I250 citation for the same key."""
    led = _genesis_ledger(world)
    r = led.mint_receipt("sql_query", "SELECT num_lcto, hist FROM postings",
                         ["postings.jsonl"],
                         [{"num_lcto": "000042", "hist": "Hospedagem"}],
                         observed_records=[{"file": "postings.jsonl", "record": "LCTO",
                                            "key": "000042"}])
    ok, _ = verify_flag(led, "expense_personal_mixed",
                        [{"file": "ecd.txt", "record": "I250", "key": "000042"}],
                        [r.receipt_id])
    assert ok


def test_dedup_index(world):
    led = _genesis_ledger(world)
    led.commit_baseline([{"rule_id": "MALHA-DOC-POST", "record": "C100",
                          "key": "000003", "defect_class": "unrecorded_nfe"}])
    assert is_duplicate(led, "unrecorded_nfe",
                        [{"file": "efd_contrib.txt", "record": "C100", "key": "000003"}])
    assert not is_duplicate(led, "unrecorded_nfe",
                            [{"file": "efd_contrib.txt", "record": "C100", "key": "000004"}])
    assert not is_duplicate(led, "nfe_value_mismatch",
                            [{"file": "efd_contrib.txt", "record": "C100", "key": "000003"}])


def test_leading_zero_key_normalization(world):
    """SQL rows may surface 000123 while the agent cites 123 or vice versa."""
    led = _genesis_ledger(world)
    r = led.mint_receipt("sql_query", "q", ["efd_contrib.txt"],
                         [{"num_doc": "000123"}],
                         observed_records=[{"file": "efd_contrib.txt",
                                            "record": "C100", "key": "000123"}])
    ok, _ = verify_flag(led, "unrecorded_nfe",
                        [{"file": "efd_contrib.txt", "record": "C100", "key": "123"}],
                        [r.receipt_id])
    assert ok


def test_jsonl_roundtrip_entries_valid_json(world):
    led = _genesis_ledger(world)
    led.seal()
    lines = [json.loads(x) for x in led.to_jsonl().splitlines() if x.strip()]
    assert lines[0]["kind"] == "genesis"
    assert lines[-1]["kind"] == "seal"
    assert len(lines) == len(led.entries)
