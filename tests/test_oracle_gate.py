import json

import pytest

from malha.forge.generator import build_world, emit
from malha.oracle.oracle import agreement, recompute


def _texts(d):
    return ((d / "ecd.txt").read_text(), (d / "efd_contrib.txt").read_text(),
            (d / "postings.jsonl").read_text())


def test_clean_world_engine_silent(tmp_path):
    w = build_world(13, defect_classes=[])
    d = tmp_path / "w"
    emit(w, d)
    findings = recompute(*_texts(d))
    hard = [f for f in findings if f["layer"] in ("L1", "L2", "L3")]
    assert hard == [], f"clean world produced findings: {hard[:3]}"


def test_injected_world_oracle_agreement(tmp_path):
    w = build_world(17, defect_classes=["unbalanced_entry", "unrecorded_nfe",
                                        "participant_master_break"])
    d = tmp_path / "w"
    emit(w, d)
    findings = recompute(*_texts(d))
    defects = json.loads((d / "defects.json").read_text())
    gate = agreement(defects, findings)
    assert gate["agreement"] == 1.0, gate["per_defect"]


@pytest.mark.parametrize("cls", ["duplicate_posting", "nfe_value_mismatch",
                                 "j100_vs_i155_break", "apuracao_vs_dre",
                                 "coa_referencial_gap", "sequence_gap",
                                 "layout_violation", "control_total_forgery"])
def test_engine_detectable_oracle_agreement(tmp_path, cls):
    """New engine-detectable classes: the engine finding must cite the anchor."""
    w = build_world(29, defect_classes=[cls])
    d = tmp_path / "w"
    emit(w, d)
    findings = recompute(*_texts(d))
    defects = json.loads((d / "defects.json").read_text())
    gate = agreement(defects, findings)
    assert gate["agreement"] == 1.0, gate["per_defect"]



@pytest.mark.parametrize("cls", ["transitoria_parking", "expense_personal_mixed",
                                 "cutoff_violation",
                                 "pis_cofins_ineligible_credit"])
def test_substantive_oracle_agreement(tmp_path, cls):
    """Substantive classes are verified by oracle_check on artifacts, not by
    engine findings — the engine must stay silent on them (C2's premise)."""
    w = build_world(23, defect_classes=[cls])
    d = tmp_path / "w"
    emit(w, d)
    ecd, efd, post = _texts(d)
    findings = recompute(ecd, efd, post)
    defects = json.loads((d / "defects.json").read_text())
    gate = agreement(defects, findings, efd, post)
    assert gate["agreement"] == 1.0, gate["per_defect"]
    cls_hits = [f for f in findings if f.get("defect_class") == cls]
    assert cls_hits == [], f"engine detected a judgment class: {cls_hits}"


def test_nfe_xml_clean_world(tmp_path):
    """XML cross-checks: a clean world's doc store must produce zero findings."""
    from malha.engine.malha import run_xml
    w = build_world(31, defect_classes=[])
    d = tmp_path / "w"
    emit(w, d)
    xmls = {f"docs/nfe/{p.name}": p.read_text() for p in (d / "docs" / "nfe").glob("*.xml")}
    assert xmls
    findings = run_xml((d / "efd_contrib.txt").read_text(), xmls)
    assert findings == [], f"clean XML store produced findings: {findings[:2]}"


def test_nfe_xml_value_mismatch_detected(tmp_path):
    """Mutating an XML vNF while C100 stays must fire MALHA-NFE-VAL."""
    import re

    from malha.engine.malha import run_xml
    w = build_world(37, defect_classes=[])
    d = tmp_path / "w"
    emit(w, d)
    xmls = {f"docs/nfe/{p.name}": p.read_text() for p in (d / "docs" / "nfe").glob("*.xml")}
    fname = next(iter(xmls))
    xmls[fname] = re.sub(r"<vNF>([\d.]+)</vNF>", "<vNF>999999.99</vNF>", xmls[fname])
    findings = run_xml((d / "efd_contrib.txt").read_text(), xmls)
    assert any(f["rule_id"] == "MALHA-NFE-VAL" for f in findings), findings
