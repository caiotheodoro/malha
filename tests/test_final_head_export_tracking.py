"""Exact-final-head local-row export tracking (results/ci/final_head_export_tracking.py)."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / "results/ci"

spec = importlib.util.spec_from_file_location(
    "_malha_test_final_head_export_tracking", CI / "final_head_export_tracking.py")
xt = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = xt
spec.loader.exec_module(xt)


def test_classification_requires_a_local_row_and_hosted_evidence_is_not_a_substitute():
    hosted_only = [{"verification_state": "consistent", "local_rows": 0}]
    local = [{"verification_state": "consistent", "local_rows": 1}]
    inconsistent_local = [{"verification_state": "inconsistent", "local_rows": 1}]
    assert xt.classify(hosted_only, []) == "tracked_export_present_without_local_row"
    assert xt.classify(local, []) == "tracked_local_rows_present"
    assert xt.classify(inconsistent_local, []) == "inconsistent_tracked_export_present"
    assert xt.classify([], [{"ref": "refs/malha/final-head-local/x/y"}]) == \
        "transport_refs_present_without_tracked_local_row"


def test_tracking_check_carries_failures_of_the_immutable_evidence_layers(monkeypatch):
    def red_store(repo, out):
        out("final head local: PROBLEM (a stored file is not removed)")
        return xt.RED

    monkeypatch.setattr(xt.fx, "check", red_store)
    problems = xt.evidence_layer_problems()
    assert any("tracked export store" in p and "not removed" in p for p in problems)


def test_committed_wave16_tracking_record_is_current_and_the_non_evidence_close_is_visible():
    lines: list[str] = []
    assert xt.check(out=lines.append) == xt.OK, lines
    assert any("w16: CLOSED_AS_NON_EVIDENCE" in line for line in lines)
    # Procedural closure as non-evidence must never satisfy the strict local-evidence gate.
    assert xt.check(require_local=True, out=lambda _: None) == xt.REFUSED

    pj, pm = xt.paths("w16")
    rec = json.loads(pj.read_text())
    assert rec["schema"] == "malha-final-head-export-tracking/2"
    wave = rec["waves"][0]
    assert wave["final_head"] == xt.TRACKED_FINAL_HEADS["w16"]["final_head"]
    assert wave["verifier_finding_state"] == "closed_as_non_evidence"
    assert wave["exact_head_local_evidence_state"] == "absent"
    assert wave["status"] == "tracked_export_present_without_local_row"
    assert wave["tracked_store"]["local_rows_in_consistent_bundles"] == 0
    assert wave["tracked_store"]["consistent_bundles"] >= 1
    assert wave["open_reason"] is None
    assert "without backfill" in wave["non_evidence_close_reason"]
    assert "absence of an exported local row is not evidence" in wave["boundary"]

    provenance = wave["provenance_recovery"]
    assert provenance["state"] == "closed_as_non_evidence"
    assert provenance["input_problems"] == []
    assert all(provenance["negative_inputs"].values())
    assert provenance["witness_authentication"]["witnesses_say_local_row_was_seen_or_claimed"] is True
    assert provenance["witness_authentication"]["byte_identity_authentication_possible"] is False
    assert provenance["machine_scan"]["object_store_scan"]["objects_with_exact_head_and_local_source_marker"] == 0
    receipt = provenance["same_content_local_receipt"]
    assert receipt["is_exact_final_head"] is False
    assert receipt["same_content_outside_results_ci"] is True
    assert receipt["substitute_for_exact_head_local_row"] is False

    text = pm.read_text()
    assert "**closed_as_non_evidence**" in text and "**absent**" in text
    assert "A hosted row is not a local row" in text
    assert "not evidence that no local run occurred" in text
    assert "must not be backfilled" in text


def test_non_evidence_closure_requires_its_negative_inputs(monkeypatch):
    missing = xt.PROVENANCE_REL / "missing-machine-scan.json"
    monkeypatch.setattr(xt, "W16_PROVENANCE_SCAN_REL", missing)
    fact = xt.provenance_recovery_fact(
        "w16", xt.TRACKED_FINAL_HEADS["w16"]["final_head"], 0, [])
    assert fact["state"] == "open"
    assert fact["input_problems"]
    assert not all(fact["negative_inputs"].values())


def test_non_evidence_closure_requires_the_witness_byte_hash_gap(monkeypatch):
    original = xt.witness_fact

    def with_hash(path, final_head, repo=xt.ROOT):
        fact = original(path, final_head, repo)
        fact["records_row_or_junit_byte_hash"] = True
        return fact

    monkeypatch.setattr(xt, "witness_fact", with_hash)
    fact = xt.provenance_recovery_fact(
        "w16", xt.TRACKED_FINAL_HEADS["w16"]["final_head"], 0, [])
    assert fact["state"] == "open"
    assert fact["negative_inputs"]["witnesses_record_no_row_or_junit_byte_hash"] is False


def test_provenance_inputs_are_redacted_witnesses_and_machine_scan_not_row_bytes():
    scan = json.loads(xt.W16_PROVENANCE_SCAN.read_text())
    assert scan["schema"] == "malha-w16-localrow-machine-scan/1"
    assert scan["object_store_scan"]["objects_with_exact_head_and_local_source_marker"] == 0
    assert scan["original_checkout_presence"]["original_integrator_checkout_present"] is False
    for path in xt.W16_WITNESSES:
        rec = json.loads(path.read_text())
        assert rec["schema"] == "malha-w16-localrow-witness-excerpt/1"
        assert rec["evidential_status"].startswith("secondary witness statement")
        text = "\n".join(x["text"] for x in rec["excerpts"])
        assert "/home/" not in text and "/Users/" not in text
        assert "malha-final-head-test-run/1" not in text


def test_tracking_uses_immutable_evidence_and_writes_no_rows_or_transport_refs():
    mine = (CI / "final_head_export_tracking.py").read_text()
    assert "append_row" not in mine and "update-ref" not in mine and "push" not in mine
    for name in ("final_head_tests.py", "closure_fixedpoint.py", "closure_runbook.py"):
        assert "final_head_export_tracking" not in (CI / name).read_text()
    # The underlying evidence layers remain the content-addressed transport pins and the
    # append-only tracked export store; this reporting layer does not replace either.
    assert xt.tr.OBS_DIR.name == "observations"
    assert xt.fx.STORE == "final_head_local"
