"""Integration seams registered in PRE-REGISTRATION-V3.md: the hybrid arm's
pre-pass, the subtle-slice oracle gate, and fail-closed OCR under noise."""

import json

import pytest

from malha.env.env import PREPASS_RULESETS, AuditoriaEnvV2
from malha.env.schema import Action
from malha.eval.arms import run_arm
from malha.forge.generator import OcrBackendError, build_world, emit
from malha.model import api
from malha.oracle.oracle import agreement, recompute

CLASSES = ["cutoff_violation", "expense_personal_mixed", "scan_value_alteration",
           "scan_ineligible_credit_desc"]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    d = tmp_path_factory.mktemp("w")
    emit(build_world(104, defect_classes=CLASSES), d)
    return d


def _sigs(findings):
    return {(f.defect_class, c.record, c.key) for f in findings for c in f.citations}


def test_default_prepass_is_unchanged(world):
    env = AuditoriaEnvV2(world)
    obs = env.reset()
    assert env.prepass == "malha_rules" and obs["prepass"] == "malha_rules"
    assert not any(f.get("source") for f in env.baseline_findings)
    with pytest.raises(ValueError):
        AuditoriaEnvV2(world, prepass="nope")
    assert "ocr_rules_book4" in PREPASS_RULESETS


@pytest.mark.parametrize("prepass", ["malha_rules_book4", "ocr_rules_book4"])
def test_book4_prepass_locks_the_floor_findings(world, prepass):
    env = AuditoriaEnvV2(world, arm="agent_v2_vlm_book4+test", prepass=prepass)
    obs = env.reset()
    assert env.n_calls == 0                       # outside the tool budget
    env.step(Action(kind="submit"))
    got = _sigs(env.result().findings)
    floor = run_arm(prepass, world)
    # every floor finding except assist-rule warnings is locked in the baseline
    want = {s for f in floor.findings if not (f.detail or "").startswith("MALHA-SEQ-GAP")
            for s in _sigs([f])}
    assert want <= got
    extras = [f for f in env.baseline_findings if f.get("source")]
    assert {f["source"] for f in extras} <= {"book4", "ocr_rules"}
    assert {"cutoff_violation", "expense_personal_mixed"} <= {f["defect_class"] for f in extras}
    if prepass == "ocr_rules_book4":
        assert {"scan_value_alteration", "scan_ineligible_credit_desc"} \
            <= {f["defect_class"] for f in extras}
    else:
        assert not any(f["defect_class"].startswith("scan_") for f in extras)
    # locked findings are in the brief and re-flagging one is a no-op duplicate
    assert "cutoff_violation" in obs["instruction"]
    assert env.ledger.verify_chain()
    env2 = AuditoriaEnvV2(world, prepass=prepass)
    env2.reset()
    f = extras[0]
    ob = env2.step(Action(kind="flag_finding", args={
        "defect_class": f["defect_class"], "receipt_ids": [],
        "citations": [{"file": f["file"], "record": f["record"], "key": f["key"]}]}))
    assert "ALREADY_COMMITTED" in ob.result and not env2.agent_findings


def test_prepass_never_reads_truth(world, tmp_path):
    import shutil
    d = tmp_path / "w"
    shutil.copytree(world, d)
    (d / "defects.json").write_text("[]")
    shutil.rmtree(d / "truth")
    a = AuditoriaEnvV2(world, prepass="ocr_rules_book4")
    b = AuditoriaEnvV2(d, prepass="ocr_rules_book4")
    a.reset()
    b.reset()
    assert a.baseline_findings == b.baseline_findings


def test_hybrid_driver_prompt_and_vision(monkeypatch):
    import sys
    import types
    fake = types.ModuleType("openai")          # the driver only constructs a client
    fake.OpenAI = lambda **kw: types.SimpleNamespace(**kw)
    monkeypatch.setitem(sys.modules, "openai", fake)
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    hyb = api.make_arm_v2("agent_v2_vlm_book4+glm-flash")
    vlm = api.make_arm_v2("agent_v2_vlm+glm-flash")
    fixed = api.make_arm_v2("agent_v2_fixed+glm-flash")
    assert hyb.vision and vlm.vision and not fixed.vision
    assert vlm.system == api.SYSTEM_V2 == fixed.system
    assert hyb.system == api.SYSTEM_V2_BOOK4 and hyb.system.startswith(api.SYSTEM_V2)
    assert hyb.model == vlm.model and hyb.max_calls == vlm.max_calls == 25


def test_subtle_oracle_gate(tmp_path):
    lex = ["scan_personal_expense", "scan_ineligible_credit_desc",
           "expense_personal_mixed", "scan_cutoff_delivery"]
    emit(build_world(103, defect_classes=lex + ["unrecorded_nfe"],
                     lexical_profile="subtle"), tmp_path)
    efd = (tmp_path / "efd_contrib.txt").read_text()
    post = (tmp_path / "postings.jsonl").read_text()
    ocr = {p.stem: json.loads(p.read_text())["full_text"]
           for p in (tmp_path / "truth" / "ocr_perfect").glob("*.json")}
    defects = json.loads((tmp_path / "defects.json").read_text())
    findings = recompute((tmp_path / "ecd.txt").read_text(), efd, post)
    assert agreement(defects, findings, efd, post, ocr)["agreement"] < 1.0   # keyword oracle
    gate = agreement(defects, findings, efd, post, ocr, lexical_profile="subtle")
    assert gate["agreement"] == 1.0, gate["per_defect"]
    # the gate recomputes: remove the evidence and it must fail
    blank = {k: "" for k in ocr}
    gate2 = agreement(defects, findings, efd, post, blank, lexical_profile="subtle")
    missed = {p["defect_class"] for p in gate2["per_defect"] if not p["found"]}
    assert {"scan_personal_expense", "scan_ineligible_credit_desc",
            "scan_cutoff_delivery"} <= missed


def test_noisy_world_fails_closed_without_tesseract(tmp_path, monkeypatch):
    monkeypatch.setenv("MALHA_TESSERACT_CMD", str(tmp_path / "no-such-binary"))
    monkeypatch.delenv("MALHA_ALLOW_PERFECT_OCR_FALLBACK", raising=False)
    w = build_world(105, defect_classes=[])
    with pytest.raises(OcrBackendError):
        emit(w, tmp_path / "w", scan_noise="noisy_scan")
    emit(w, tmp_path / "c", scan_noise="clean")              # clean never needs it
    man = json.loads((tmp_path / "c" / "world.json").read_text())
    assert man["ocr_backend_used"] and all(b.startswith("perfect") for b in man["ocr_backend_used"])
