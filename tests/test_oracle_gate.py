import json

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
