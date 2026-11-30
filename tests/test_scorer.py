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


def test_strict_scoring_accepts_i200_i250_parent_child_same_key():
    defects = [{"defect_class": "unbalanced_entry", "anchors": [
        {"file": "ecd.txt", "record": "I250", "key": "L1"}]}]
    findings = [{"defect_class": "unbalanced_entry", "citations": [
        {"file": "ecd.txt", "record": "I200", "key": "L1"}]}]
    assert score(defects, findings, 1000, strict=True)["tp"] == 1
    wrong_key = [{"defect_class": "unbalanced_entry", "citations": [
        {"file": "ecd.txt", "record": "I200", "key": "L2"}]}]
    assert score(defects, wrong_key, 1000, strict=True)["tp"] == 0
