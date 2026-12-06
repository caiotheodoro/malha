"""Exact CI-receipt closure machinery and integration execution rehearsal (D272).

The committed artifact is compared byte for byte with what the program writes. The
state-machine rehearsal exercises ordering controls only: no validation run, hosted
download, receipt replacement or close is performed here.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"
spec = importlib.util.spec_from_file_location("_malha_test_ci_receipt_closure",
                                              CI / "ci_receipt_closure.py")
crc = importlib.util.module_from_spec(spec)
sys.modules["_malha_test_ci_receipt_closure"] = crc
spec.loader.exec_module(crc)


def test_the_committed_artifacts_are_what_the_script_writes():
    lines: list[str] = []
    assert crc.check(out=lines.append) == crc.OK, lines
    for path, text in crc.outputs().items():
        assert path.read_text() == text


def test_the_wave19_base_case_is_recomputed_as_stale_moved_wave16_receipts():
    rec = crc.build()
    assert rec["problems"] == []
    base = rec["wave19_base_case"]
    assert base["pin"]["head"] == "12434422b230c4c2fd244ee0775c91ddc9e9e42e"
    assert base["reading"]["all_three_slot_receipts_present"] is True
    assert base["reading"]["all_three_are_prior_wave_byte_copies"] is True
    assert base["reading"]["ci_layer_holds"] is False
    rows = base["slot_rows"]
    assert len(rows) == 3
    assert {r["path"] for r in rows} == set(crc.ci.RECEIPTS)
    for row in rows:
        assert row["status"] == "stale_moved_archived_receipt"
        assert row["bytes_are_the_prior_wave_archive_copy"] is True
        assert row["stale_content"] is True
        assert row["run_commit"] != base["pin"]["head"]
        assert "byte_identical_to_stored_receipt" in row["codes"]


def test_the_integration_order_places_exact_fetch_after_the_pushed_entry_and_before_atomic_close():
    order = crc.ordering()
    ids = [x["id"] for x in order]
    assert ids == [
        "do_not_install_the_integration_green_run_as_closure",
        "reconcile_into_the_exact_closure_branch",
        "run_the_local_fresh_receipt_once",
        "strict_fetch_the_two_hosted_receipts",
        "check_all_three_receipts_before_the_atomic_commit",
        "only_then_release_close_and_verify_the_wave_fixed_point",
    ]
    assert ids.index("run_the_local_fresh_receipt_once") < ids.index("strict_fetch_the_two_hosted_receipts")
    assert ids.index("strict_fetch_the_two_hosted_receipts") < ids.index("check_all_three_receipts_before_the_atomic_commit")
    assert ids.index("check_all_three_receipts_before_the_atomic_commit") < ids.index("only_then_release_close_and_verify_the_wave_fixed_point")
    strict = next(x for x in order if x["id"] == "strict_fetch_the_two_hosted_receipts")
    assert "exact local HEAD" in strict["action"]
    assert "API zip digests" in strict["action"]
    assert "before any slot byte is written" in strict["action"]
    local = next(x for x in order if x["id"] == "run_the_local_fresh_receipt_once")
    assert "copying either hosted artifact there is fabrication" in local["action"]
    assert "not run by this worker lane" in local["actor"]


def test_the_rehearsal_valid_sequence_and_every_control_are_as_expected():
    reh = crc.rehearsal()
    assert reh["all_as_expected"] is True
    assert reh["valid_sequence"]["all_as_expected"] is True
    assert reh["valid_sequence"]["final_state"]["verified"] is True
    assert reh["control_coverage"]["missing"] == []
    assert all(row["as_expected"] for row in reh["negative_controls"])
    exercised = {row["expected_control"] for row in reh["negative_controls"]}
    assert exercised == set(crc.CONTROLS)


def test_direct_negative_controls_do_not_change_state():
    state, events = crc.play(crc.VALID_SEQUENCE)
    assert state["verified"] and not events[-1]["refused"]

    aligned, _ = crc.play(crc.VALID_SEQUENCE[:1])
    changed, bad = crc.apply_action(aligned, "copy_hosted_receipt_to_local")
    assert changed is aligned and bad["control"] == "local_receipt_not_fabricated"

    before_fetch, _ = crc.play(crc.VALID_SEQUENCE[:4])
    changed, bad = crc.apply_action(before_fetch, "fetch_hosted_receipts", "current_red_slot")
    assert changed is before_fetch and bad["control"] == "current_red_evidence_preserved"

    before_atomic, _ = crc.play(crc.VALID_SEQUENCE[:6])
    changed, bad = crc.apply_action(before_atomic, "release_close")
    assert changed is before_atomic and bad["control"] == "atomic_receipt_commit_before_release_close"

    after_fetch, _ = crc.play(crc.VALID_SEQUENCE[:5])
    changed, bad = crc.apply_action(after_fetch, "verify_wave_closure")
    assert changed is after_fetch and bad["control"] == "hosted_green_not_wave_closure"


def test_make_ci_fetch_uses_the_exact_closure_mode_and_worker_commands_claim_no_execution():
    mk = (ROOT / "Makefile").read_text()
    target = next(line for line in mk.splitlines() if line.startswith("ci-fetch:"))
    recipe = mk.split("ci-fetch:", 1)[1].split("\n\t", 1)[1].splitlines()[0]
    assert "exact local HEAD" in target
    assert "--fetch-receipt --exact-closure --require-green" in recipe
    text = (CI / "ci_receipt_closure" / "OPERATOR_COMMANDS.md").read_text()
    assert "This worker lane ran none" in text
    assert "make fresh-receipt CI_TIER=full" in text
    assert "make ci-fetch CI_BRANCH=hillclimb/w17-integrated-malha" in text
    assert "make ci-receipt-check-all" in text
    assert "CLOSURE_FLAGS=--push" not in text


def test_the_committed_real_dry_run_is_validation_metadata_not_receipt_or_closure_evidence():
    rec, problems = crc.dry_run_record()
    assert problems == []
    assert rec["write"] is False and rec["receipt_bytes_written"] is False
    assert rec["closure_evidence"] is False and rec["receipt_bytes_committed_here"] is False
    result = rec["result"]
    assert result["run_id"] == crc.W19_BASE["hosted_run_id"]
    assert result["workflow_path"] == crc.ci.WORKFLOW_FILE
    assert result["local_head"] == result["remote_head"] == crc.W19_BASE["head"]
    assert result["problems"] == [] and result["exact_head_bound"] is True
    assert sorted(result["tiers"]) == ["extended", "full"]
    assert all(row["receipt_problems"] == [] for row in result["tiers"].values())
    assert all(row["artifact_zip_digest"] == "sha256:" + row["artifact_zip_sha256"]
               for row in result["tiers"].values())
    assert all(row["disposition"].startswith("would_") for row in result["stored"])
    assert crc.ci.RECEIPT not in {row["path"] for row in result["stored"]}
    artifact = json.loads((CI / "ci_receipt_closure" / "CI_RECEIPT_CLOSURE.json").read_text())
    summary = artifact["real_exact_fetch_dry_run"]
    assert summary["run_id"] == result["run_id"]
    assert summary["receipt_bytes_written"] is False and summary["closure_evidence"] is False
    assert set(summary["receipt_sha256_by_tier"]) == {"extended", "full"}
    readme = (CI / "ci_receipt_closure" / "README.md").read_text()
    assert "Real exact-fetch dry run (metadata, not a receipt)" in readme
    assert "does not count as wave closure" in readme


def test_the_artifact_disclaims_receipt_work_and_wave_closure():
    artifact = json.loads((CI / "ci_receipt_closure" / "CI_RECEIPT_CLOSURE.json").read_text())
    assert artifact["exact_fetch_contract"]["constructs_or_repairs_receipt_json"] is False
    assert artifact["exact_fetch_contract"]["writes_local_receipt"] is False
    assert artifact["exact_fetch_contract"]["overwrites_current_red_evidence"] is False
    assert "no receipt was run, installed, edited, fabricated or committed by this lane" in artifact["non_claims"]
    assert any("validation metadata only; it installed no slot byte" in x for x in artifact["non_claims"])
    assert "the wave-19 green integration run is not counted as wave-17 closure evidence" in artifact["non_claims"]
    readme = (CI / "ci_receipt_closure" / "README.md").read_text()
    assert "fresh-clone` is the extended tier and `fresh-clone-tex` is the full tier" in readme
    assert "not a close, not a validation receipt" in readme
