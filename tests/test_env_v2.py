"""AuditoriaEnvV2 tests — pre-pass locking, fail-closed findings, warning
adjudication, budget, result merging, ledger determinism."""

import json

import pytest

from malha.env.env import TOOL_BUDGET_V2, AuditoriaEnvV2
from malha.env.schema import Action
from malha.forge.generator import build_world, emit


@pytest.fixture()
def world_nfe(tmp_path):
    w = build_world(42, defect_classes=["unrecorded_nfe"])
    d = tmp_path / "w"
    emit(w, d)
    defects = json.loads((d / "defects.json").read_text())
    return d, defects


@pytest.fixture()
def world_seqgap(tmp_path):
    w = build_world(42, defect_classes=["sequence_gap"])
    d = tmp_path / "w"
    emit(w, d)
    return d


def test_prepass_locks_baseline_zero_budget(world_nfe):
    d, _defects = world_nfe
    env = AuditoriaEnvV2(d)
    obs = env.reset()
    assert obs["n_baseline"] >= 1
    assert env.n_calls == 0  # pre-pass is outside the agent tool budget
    assert env.ledger.entries[0].kind == "genesis"
    kinds = [e.kind for e in env.ledger.entries]
    assert "baseline_finding" in kinds


def test_baseline_in_result_even_if_agent_submits_immediately(world_nfe):
    d, _defects = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    env.step(Action(kind="submit"))
    res = env.result()
    classes = [f.defect_class for f in res.findings]
    assert "unrecorded_nfe" in classes  # the deterministic layer's catch


def test_seqgap_becomes_warning_not_baseline(world_seqgap):
    env = AuditoriaEnvV2(world_seqgap)
    obs = env.reset()
    # v1 injector wart: renumbering the last lançamento +2 vacates TWO numbers,
    # so one injected defect surfaces two MALHA-SEQ-GAP warnings (fixed in v2
    # generation behind GEN_VERSION=2.0 — see docs/DECISIONS.md).
    assert obs["n_warnings"] >= 1
    assert all(f.get("defect_class") != "sequence_gap"
               for f in env.baseline_findings)


def test_adjudication_flow(world_seqgap):
    env = AuditoriaEnvV2(world_seqgap)
    env.reset()
    wid = next(iter(env.ledger.warnings))
    # without receipts -> rejected
    r = env.step(Action(kind="adjudicate_warning", args={
        "finding_id": wid, "verdict": "confirm", "receipt_ids": [],
        "rationale": "x"}))
    assert not r.ok
    # with a real receipt -> confirmed, finding enters the result
    r = env.step(Action(kind="sql_query", args={
        "sql": "SELECT num_lcto FROM ecd_i200 ORDER BY line_no LIMIT 10"}))
    import re as _re
    rid = "rcpt_" + _re.findall(r"rcpt_(\d+)", r.result)[-1]
    r = env.step(Action(kind="adjudicate_warning", args={
        "finding_id": wid, "verdict": "confirm", "receipt_ids": [rid],
        "rationale": "missing number never posted"}))
    assert r.ok
    env.step(Action(kind="submit"))
    res = env.result()
    assert "sequence_gap" in [f.defect_class for f in res.findings]
    # double adjudication rejected
    env2 = AuditoriaEnvV2(world_seqgap)
    env2.reset()
    w2 = next(iter(env2.ledger.warnings))
    env2.step(Action(kind="sql_query", args={"sql": "SELECT num_lcto FROM ecd_i200 LIMIT 1"}))
    env2.step(Action(kind="adjudicate_warning", args={
        "finding_id": w2, "verdict": "dismiss", "receipt_ids": ["rcpt_0001"],
        "rationale": "benign"}))
    r = env2.step(Action(kind="adjudicate_warning", args={
        "finding_id": w2, "verdict": "confirm", "receipt_ids": ["rcpt_0001"],
        "rationale": "changed my mind"}))
    assert not r.ok


def test_dismissed_warning_not_in_result(world_seqgap):
    env = AuditoriaEnvV2(world_seqgap)
    env.reset()
    wid = next(iter(env.ledger.warnings))
    env.step(Action(kind="sql_query", args={"sql": "SELECT num_lcto FROM ecd_i200 LIMIT 1"}))
    env.step(Action(kind="adjudicate_warning", args={
        "finding_id": wid, "verdict": "dismiss", "receipt_ids": ["rcpt_0001"],
        "rationale": "benign renumbering"}))
    env.step(Action(kind="submit"))
    assert "sequence_gap" not in [f.defect_class for f in env.result().findings]


def test_fail_closed_flag(world_nfe):
    d, _ = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    r = env.step(Action(kind="flag_finding", args={
        "defect_class": "expense_personal_mixed",
        "citations": [{"file": "ecd.txt", "record": "I250", "key": "000010"}],
        "detail": "fabricated"}))
    assert not r.ok
    assert env.ledger.n_rejected() == 1
    assert len(env.agent_findings) == 0  # rejected findings never enter scoring


def test_duplicate_baseline_flag_is_noop(world_nfe):
    d, defects = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    anchor = defects[0]["anchors"][0]
    r = env.step(Action(kind="sql_query", args={
        "sql": f"SELECT num_doc FROM efd_c100 WHERE num_doc = '{anchor['key']}'"}))
    import re as _re
    rid = "rcpt_" + _re.findall(r"rcpt_(\d+)", r.result)[-1]
    n_before = len(env.agent_findings)
    r = env.step(Action(kind="flag_finding", args={
        "defect_class": defects[0]["defect_class"],
        "citations": [{"file": anchor["file"], "record": anchor["record"],
                       "key": anchor["key"]}],
        "receipt_ids": [rid], "detail": "redundant"}))
    assert r.ok and "ALREADY_COMMITTED" in r.result
    assert len(env.agent_findings) == n_before


def test_sql_injection_rejected(world_nfe):
    d, _ = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    r = env.step(Action(kind="sql_query", args={
        "sql": "SELECT * FROM ecd_i250; DROP TABLE ecd_i250"}))
    assert not r.ok
    r = env.step(Action(kind="sql_query", args={"sql": "DELETE FROM ecd_i250"}))
    assert not r.ok


def test_tool_budget(world_nfe):
    d, _ = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    for _ in range(TOOL_BUDGET_V2):
        env.step(Action(kind="ledger_summary"))
    r = env.step(Action(kind="ledger_summary"))
    assert not r.ok and "budget" in r.result


def test_ledger_determinism_same_actions(world_nfe):
    d, _ = world_nfe

    def run():
        env = AuditoriaEnvV2(d)
        env.reset()
        env.step(Action(kind="sql_query", args={
            "sql": "SELECT num_doc, vl_doc FROM efd_c100 ORDER BY vl_doc DESC LIMIT 5"}))
        env.step(Action(kind="ledger_summary"))
        env.step(Action(kind="submit"))
        return env.ledger.to_jsonl(), env.ledger.root_hash
    a1, h1 = run()
    a2, h2 = run()
    assert a1 == a2 and h1 == h2


def test_non_enforce_mode_accepts_without_receipts(world_nfe):
    """agent_v2_sql ablation: same surface, no fail-closed verification."""
    d, _ = world_nfe
    env = AuditoriaEnvV2(d, enforce_ledger=False)
    env.reset()
    r = env.step(Action(kind="flag_finding", args={
        "defect_class": "expense_personal_mixed",
        "citations": [{"file": "ecd.txt", "record": "I250", "key": "000010"}],
        "detail": "unverified"}))
    assert r.ok
    assert len(env.agent_findings) == 1


def test_ledger_export(world_nfe, tmp_path):
    d, _ = world_nfe
    env = AuditoriaEnvV2(d)
    env.reset()
    env.step(Action(kind="submit"))
    out = tmp_path / "ledger.jsonl"
    env.export_ledger(out)
    lines = [json.loads(x) for x in out.read_text().splitlines()]
    assert lines[-1]["kind"] == "seal"


def test_adjudicate_warning_matches_tools_v2_schema(world_seqgap):
    """D033 regression test: TOOLS_V2 uses warning_id + confirm/dismiss."""
    import re as _re
    env = AuditoriaEnvV2(world_seqgap)
    env.reset()
    wid = next(iter(env.ledger.warnings))
    r = env.step(Action(kind="sql_query", args={
        "sql": "SELECT num_lcto FROM ecd_i200 ORDER BY line_no LIMIT 10"}))
    rid = "rcpt_" + _re.findall(r"rcpt_(\d+)", r.result)[-1]
    r = env.step(Action(kind="adjudicate_warning", args={
        "warning_id": wid, "verdict": "confirm", "receipt_ids": [rid],
        "rationale": "confirmed gap"}))
    assert r.ok
    env.step(Action(kind="submit"))
    assert "sequence_gap" in [f.defect_class for f in env.result().findings]


def test_scan_image_b64_returns_valid_png(tmp_path):
    """D033 VLM arm: scan_image_b64 returns valid base64 PNG from visible scans."""
    import base64
    w = build_world(42, defect_classes=["scan_value_alteration"])
    d = tmp_path / "w_scan"
    emit(w, d, scan_noise="noisy_scan")
    env = AuditoriaEnvV2(d)
    env.reset()
    scans = sorted(p.stem for p in (d / "docs" / "ocr").glob("*.json"))
    assert scans
    b64 = env.scan_image_b64(scans[0])
    assert b64 is not None
    raw = base64.b64decode(b64)
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
