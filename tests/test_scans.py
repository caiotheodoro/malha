"""v2 scan layer: byte-identical determinism, noise regimes, oracle on scan classes."""
import json
import tempfile
from pathlib import Path

import pytest

from malha.forge.generator import build_world, emit, world_hash
from malha.oracle.oracle import agreement, recompute

SCAN_CLASSES = ["scan_personal_expense", "scan_cutoff_delivery",
                "scan_value_alteration", "scan_ineligible_credit_desc"]


def _gen(seed=42, defects=None, noise="clean"):
    w = build_world(seed, defect_classes=defects or SCAN_CLASSES)
    td = tempfile.mkdtemp()
    emit(w, Path(td), scan_noise=noise)
    return Path(td)


def test_scans_exist_and_cached():
    td = _gen()
    scans = sorted((td / "docs" / "scans").glob("*.png"))
    ocrs = sorted((td / "docs" / "ocr").glob("*.json"))
    assert len(scans) >= 10
    assert len(scans) == len(ocrs)
    doc = json.loads(ocrs[0].read_text())
    assert {"doc_id", "doc_type", "rel_path", "image_sha256", "backend_name",
            "backend_version", "spans", "full_text", "mean_conf"} <= set(doc)
    assert doc["backend_name"] == "perfect_layout"
    assert doc["mean_conf"] == 1.0


@pytest.mark.parametrize("noise", ["clean", "mild_scan", "noisy_scan"])
def test_byte_identical_regeneration(noise):
    a, b = _gen(seed=7, noise=noise), _gen(seed=7, noise=noise)
    assert world_hash(a) == world_hash(b)
    pa = sorted((a / "docs" / "scans").glob("*.png"))
    pb = sorted((b / "docs" / "scans").glob("*.png"))
    assert len(pa) == len(pb) and len(pa) > 0
    for x, y in zip(pa, pb):
        assert x.read_bytes() == y.read_bytes()


def test_noise_changes_bytes_but_not_clean_identity():
    a = _gen(seed=7, noise="clean")
    n = _gen(seed=7, noise="noisy_scan")
    pa = sorted((a / "docs" / "scans").glob("*.png"))
    pn = sorted((n / "docs" / "scans").glob("*.png"))
    assert any(x.read_bytes() != y.read_bytes() for x, y in zip(pa, pn))


def test_ocr_cache_is_byte_deterministic():
    a, b = _gen(seed=99), _gen(seed=99)
    for x, y in zip(sorted((a / "docs" / "ocr").glob("*.json")),
                    sorted((b / "docs" / "ocr").glob("*.json"))):
        assert x.read_bytes() == y.read_bytes()


@pytest.mark.parametrize("cls", SCAN_CLASSES)
def test_oracle_recomputes_scan_defects(cls):
    td = _gen(seed=42, defects=[cls])
    findings = recompute((td / "ecd.txt").read_text(),
                         (td / "efd_contrib.txt").read_text(),
                         (td / "postings.jsonl").read_text())
    defects = json.loads((td / "defects.json").read_text())
    ocr_texts = {jp.stem: json.loads(jp.read_text()).get("full_text", "")
                 for jp in (td / "docs" / "ocr").glob("*.json")}
    gate = agreement(defects, findings, (td / "efd_contrib.txt").read_text(),
                     (td / "postings.jsonl").read_text(), ocr_texts)
    assert gate["agreement"] == 1.0, gate


def test_clean_world_no_scan_false_positives():
    """Oracle scan checks must not fire on a defect-free world's scans."""
    td = _gen(seed=5, defects=[])
    findings = recompute((td / "ecd.txt").read_text(),
                         (td / "efd_contrib.txt").read_text(),
                         (td / "postings.jsonl").read_text())
    scan_hits = [f for f in findings if f.get("rule_id", "").startswith("ORACLE-SCAN")]
    assert scan_hits == []
