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


def test_committed_wave16_tracking_record_is_current_and_the_negative_is_visible():
    lines: list[str] = []
    assert xt.check(out=lines.append) == xt.OK, lines
    assert any("w16: OPEN" in line for line in lines)
    assert xt.check(require_local=True, out=lambda _: None) == xt.REFUSED

    pj, pm = xt.paths("w16")
    rec = json.loads(pj.read_text())
    wave = rec["waves"][0]
    assert wave["final_head"] == xt.TRACKED_FINAL_HEADS["w16"]["final_head"]
    assert wave["verifier_finding_state"] == "open"
    assert wave["status"] == "tracked_export_present_without_local_row"
    assert wave["tracked_store"]["local_rows_in_consistent_bundles"] == 0
    assert wave["tracked_store"]["consistent_bundles"] >= 1
    assert wave["open_reason"] and "not reconstructed" in wave["open_reason"]
    assert "absence of an exported local row is not evidence" in wave["boundary"]

    text = pm.read_text()
    assert "**open**" in text and "A hosted row is not a local row" in text
    assert "not evidence that no local run occurred" in text


def test_tracking_uses_immutable_evidence_and_writes_no_rows_or_transport_refs():
    mine = (CI / "final_head_export_tracking.py").read_text()
    assert "append_row" not in mine and "update-ref" not in mine and "push" not in mine
    for name in ("final_head_tests.py", "closure_fixedpoint.py", "closure_runbook.py"):
        assert "final_head_export_tracking" not in (CI / name).read_text()
    # The underlying evidence layers remain the content-addressed transport pins and the
    # append-only tracked export store; this reporting layer does not replace either.
    assert xt.tr.OBS_DIR.name == "observations"
    assert xt.fx.STORE == "final_head_local"
