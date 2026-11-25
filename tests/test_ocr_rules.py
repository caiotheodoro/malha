"""ocr_rules deterministic floor: hits scan defects, malha_rules blind to them."""
import tempfile
from pathlib import Path

from malha.eval.arms import run_arm
from malha.forge.generator import build_world, emit


def _world(seed=42, defects=None):
    w = build_world(seed, defect_classes=defects or ["scan_personal_expense"])
    td = tempfile.mkdtemp()
    emit(w, Path(td), scan_noise="clean")
    return td


def test_ocr_rules_catches_scan_defects_zero_fp():
    classes = ["scan_personal_expense", "scan_cutoff_delivery",
               "scan_value_alteration", "scan_ineligible_credit_desc"]
    td = _world(defects=classes)
    res = run_arm("ocr_rules", td)
    found = {f.defect_class for f in res.findings}
    assert found == set(classes)
    assert len(res.findings) == len(classes)  # exactly one each — no FPs


def test_malha_rules_blind_to_scan_layer():
    td = _world(defects=["scan_personal_expense"])
    res = run_arm("malha_rules", td)
    assert not any(f.defect_class.startswith("scan_") for f in res.findings)
