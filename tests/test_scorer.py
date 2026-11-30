"""Regression tests for strict citation matching."""

from malha.eval.scorer import score


def _inputs(citation):
    defects = [{
        "defect_class": "x",
        "anchors": [{"record": "I250", "key": "K1"}],
        "loss_frac": 0,
    }]
    findings = [{"defect_class": "x", "citations": [citation]}]
    return defects, findings


def test_legacy_substring_match_still_supported():
    defects, findings = _inputs({"record": "I250", "key": "prefix-K1-suffix"})
    assert score(defects, findings, 1000)["tp"] == 1


def test_strict_rejects_substring_key():
    defects, findings = _inputs({"record": "I250", "key": "prefix-K1-suffix"})
    assert score(defects, findings, 1000, strict=True)["tp"] == 0


def test_strict_rejects_wrong_record_even_with_exact_key():
    defects, findings = _inputs({"record": "C100", "key": "K1"})
    assert score(defects, findings, 1000, strict=True)["tp"] == 0


def test_strict_accepts_exact_record_and_key():
    defects, findings = _inputs({"record": "I250", "key": "K1"})
    assert score(defects, findings, 1000, strict=True)["tp"] == 1
