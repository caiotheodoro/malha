"""D119: the oracle gate asked in the other direction.

The instrument tests use hand-written ledgers of a few lines, so they need no
world, no scan and no OCR. The artifact tests read the committed report; none
of them needs the pool."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "results/v22_oracle_converse/oracle_converse.json"
SUMMARY = REPO / "results/v22_oracle_converse/SUMMARY.md"


def _load(name: str):
    key = f"_malha_{name}"
    if key in sys.modules:
        return sys.modules[key]
    s = importlib.util.spec_from_file_location(key, REPO / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(s)
    sys.modules[key] = mod
    s.loader.exec_module(mod)
    return mod


P = _load("posthoc_oracle_converse")


@pytest.fixture(scope="module")
def art() -> dict:
    return json.loads(ART.read_text())


def _lcto(num: str, cta: str, hist: str = "Despesa", doc: str | None = None) -> str:
    row = {"num_lcto": num, "dt_lcto": "2025-12-30", "vl_lcto": "10.00", "ind_lcto": "N",
           "lines": [{"cod_cta": cta, "dc": "D", "vl": "10.00", "hist": hist},
                     {"cod_cta": "1.01.01", "dc": "C", "vl": "10.00", "hist": hist}]}
    if doc:
        row["doc_id"] = doc
    return json.dumps(row)


# ------------------------------------------------------------ the instrument

def test_a_lookalike_outside_the_injection_log_is_reported():
    """Two entries park in the transitory account; the log names one."""
    post = "\n".join([_lcto("000001", "4.03.01"), _lcto("000002", "3.01.01"),
                      _lcto("000003", "4.03.01")])
    defects = [{"defect_class": "transitoria_parking", "params": {"num_lcto": "000001"}}]
    out = P.converse_world("", post, {}, defects, "overt", P.BOOK_SITED)
    v = out["transitoria_parking"]
    assert v["sites_examined"] == 3
    assert v["injected"] == v["injected_recomputed_at_its_site"] == 1
    assert v["satisfied"] == 2
    assert v["satisfied_not_injected"] == [["000003"]]


def test_a_world_whose_log_is_complete_reports_nothing():
    post = "\n".join([_lcto("000001", "4.03.01"), _lcto("000002", "3.01.01")])
    defects = [{"defect_class": "transitoria_parking", "params": {"num_lcto": "000001"}}]
    out = P.converse_world("", post, {}, defects, "overt", P.BOOK_SITED)
    assert all(v["satisfied_not_injected"] == [] for v in out.values())
    assert out["transitoria_parking"]["satisfied_and_injected"] == 1


def test_the_personal_marker_is_found_wherever_the_frozen_check_finds_it():
    post = "\n".join([_lcto("000001", "3.01.01", "DESPESA PESSOAL SOCIO"),
                      _lcto("000002", "3.01.01", "Material de escritório")])
    out = P.converse_world("", post, {}, [], "overt", ("expense_personal_mixed",))
    assert out["expense_personal_mixed"]["satisfied_not_injected"] == [["000001"]]


def test_an_injected_site_outside_the_candidate_set_is_visible_in_the_report():
    """If the enumeration missed how a site is linked, the two counts differ."""
    post = _lcto("000001", "3.01.01")
    defects = [{"defect_class": "transitoria_parking", "params": {"num_lcto": "999999"}}]
    v = P.converse_world("", post, {}, defects, "overt", ("transitoria_parking",))[
        "transitoria_parking"]
    assert v["injected"] == 1 and v["injected_inside_candidate_set"] == 0


def test_scan_sites_come_from_file_names_and_ledger_document_ids():
    post = "\n".join([_lcto("000007", "3.01.01", doc="TRAVEL-000056"),
                      _lcto("000008", "3.01.01", doc="NFE-000181")])
    c = P.candidate_sites("", post, {"TRAVEL-000056": "", "NFE-000181-CANH": ""})
    assert c["scan_personal_expense"] == [
        {"num_lcto": "000008", "scan_id": "NFE-000181-CANH"},
        {"num_lcto": "000007", "scan_id": "TRAVEL-000056"}]
    assert {"num_doc": "000181", "scan_id": "NFE-000181-CANH"} in c["scan_cutoff_delivery"]


def test_the_script_defines_no_predicate_of_its_own():
    """It calls the frozen checks; none of their vocabulary or accounts is copied."""
    src = (REPO / "scripts/posthoc_oracle_converse.py").read_text()
    code = src.split('"""', 2)[2]
    for word in ("PESSOAL", "RESORT", "4.03.01", "1.01.04", "VEICULO", "viagem"):
        assert word not in code, word
    assert "O.oracle_check(" in code and "O.oracle_check_scan(" in code
    assert "O.oracle_check_subtle(" in code


def test_frozen_check_refuses_an_engine_class():
    with pytest.raises(ValueError):
        P.frozen_check("unbalanced_entry", {}, "", "", {}, "overt")


def test_match_kind_is_the_gates_rule():
    d = {"defect_class": "duplicate_posting",
         "anchors": [{"file": "ecd.txt", "record": "I200", "key": "000010"}]}
    f = {"defect_class": "duplicate_posting", "record": "I200", "key": "000010"}
    assert P.match_kind(d, f) == "record_and_key"
    assert P.match_kind(d, {**f, "record": "I250"}) == "key_at_another_record"
    assert P.match_kind(d, {**f, "key": "000011"}) is None
    assert P.match_kind(d, {**f, "defect_class": "sequence_gap"}) is None
    keyless = {"defect_class": "control_total_forgery",
               "anchors": [{"file": "ecd.txt", "record": "9900"}]}
    anywhere = {"defect_class": "control_total_forgery", "record": "9900", "key": "whatever"}
    assert P.match_kind(keyless, anywhere) == "record_type_only_anchor_has_no_key"


def test_match_kind_agrees_with_the_frozen_gate():
    from malha.oracle.oracle import agreement
    d = {"defect_class": "duplicate_posting",
         "anchors": [{"file": "ecd.txt", "record": "I200", "key": "000010"}]}
    for f in ({"defect_class": "duplicate_posting", "record": "I200", "key": "000010"},
              {"defect_class": "duplicate_posting", "record": "I250", "key": "000010"},
              {"defect_class": "duplicate_posting", "record": "I200", "key": "000011"},
              {"defect_class": "sequence_gap", "record": "I200", "key": "000010"}):
        assert (P.match_kind(d, f) is not None) == (agreement([d], [f])["found"] == 1)


def test_engine_findings_that_match_nothing_are_counted_by_kind():
    defects = [{"defect_class": "duplicate_posting",
                "anchors": [{"file": "ecd.txt", "record": "I200", "key": "000010"}]}]
    findings = [
        {"rule_id": "MALHA-DOC-DUP", "defect_class": "duplicate_posting",
         "record": "I200", "key": "000010"},
        {"rule_id": "MALHA-DOC-DUP", "defect_class": "duplicate_posting",
         "record": "I200", "key": "000099"},
        {"rule_id": "MALHA-SEQ-GAP", "defect_class": "sequence_gap",
         "record": "C100", "key": "000050"},
        {"rule_id": "L9-UNKNOWN", "defect_class": None, "record": "0000", "key": ""},
    ]
    e = P.engine_world(findings, defects)
    assert e["per_defect"] == [{"defect_class": "duplicate_posting", "match": "record_and_key"}]
    assert sorted(x["kind"] for x in e["extra"]) == [
        "class_injected_other_site", "class_not_injected_in_world", "rule_maps_to_no_class"]


def test_the_frozen_value_check_can_raise_on_text_it_was_not_written_for():
    """Part C counts this instead of repairing it."""
    efd = "|C100|0|1|P001|55|00|1|000181|x|01122025|01122025|100,00|\n"
    params = {"num_doc": "000181", "scan_id": "S"}
    assert P._visible_check("scan_value_alteration", params, efd, "",
                            {"S": "TOTAL R$ ..,"}, "overt") == "raised"
    assert P._visible_check("scan_value_alteration", params, efd, "",
                            {"S": "TOTAL R$ 100,00"}, "overt") == "no"
    assert P._visible_check("scan_value_alteration", params, efd, "",
                            {"S": "TOTAL R$ 130,00"}, "overt") == "holds"


# ------------------------------------------------------------- the artifact

def test_committed_outputs_are_current():
    assert P.main(["--check"]) == 0
    assert SUMMARY.read_text() == P.render(json.loads(ART.read_text()))


def test_every_registered_world_was_read_and_held_to_its_hash(art):
    for sl, s in art["slices"].items():
        man = json.loads((REPO / art["pool_manifests"][sl]["file"]).read_text())
        assert s["worlds_hash_verified"] == len(man["world_hashes"])
        assert s["worlds"] * len(art["noise_levels"]) == len(man["world_hashes"])


def test_the_registered_gate_is_reproduced_before_it_is_turned_around(art):
    """The same code path gives the sealed gate file's counts, misses included."""
    for s in art["slices"].values():
        g = s["registered_gate_reproduced"]
        assert g["equals_committed"] is True
        assert g["defects_found"] + sum(g["missed_classes"].values()) == g["defects_total"]


def test_every_injected_site_is_inside_the_examined_set(art):
    for s in art["slices"].values():
        for row in s["converse"]:
            assert row["injected_inside_candidate_set"] == row["injected"], row
            assert row["satisfied_and_injected"] == row["injected_recomputed_at_its_site"]
            assert row["satisfied"] == row["satisfied_and_injected"] + row["satisfied_not_injected"]
            assert row["satisfied_not_injected"] == len(row["sites_satisfied_not_injected"])


def test_engine_counts_add_up(art):
    for s in art["slices"].values():
        e = s["engine"]
        assert sum(r["n"] for r in e["match_kinds"]) == e["injected_engine_defects"]
        assert sum(e["match_kind_totals"].values()) == e["injected_engine_defects"]
        assert sum(r["n"] for r in e["detail"]) == e["findings_matching_no_injected_defect"]
        assert sum(e["by_kind"].values()) == e["findings_matching_no_injected_defect"]


def test_evidence_surface_rows_are_bounded(art):
    for s in art["slices"].values():
        for v in s["evidence_surface"].values():
            for c in v["classes"].values():
                assert c["from_truth_transcript"] <= c["injected"]
                assert (c["from_agent_visible_ocr"] + c["check_raised_on_agent_visible_ocr"]
                        <= c["injected"])
            if v["worlds_where_visible_ocr_is_the_truth_transcript"] == v["worlds"]:
                assert v["total"]["from_agent_visible_ocr"] == v["total"]["from_truth_transcript"]


def test_frozen_sources_are_the_ones_measured(art):
    import hashlib
    for p, h in art["frozen_sources_sha256"].items():
        assert hashlib.sha256((REPO / p).read_bytes()).hexdigest() == h, p


def test_the_prose_that_cites_the_report_types_no_count():
    """README, RED-TEAM and COVERAGE point at the generated summary; the figures stay there."""
    for rel, start in (("README.md", "**The oracle gate checks one direction"),
                       ("docs/COVERAGE.md", "## Oracle-gate coverage")):
        text = (REPO / rel).read_text()
        assert start in text, rel
        para = text[text.index(start):].split("\n\n")[0 if rel == "README.md" else 1]
        assert "results/v22_oracle_converse/SUMMARY.md" in text[text.index(start):]
        stripped = re.sub(r"`[^`]*`|D\d{3}|art\. \d+|section \d+(\.\d+)?", "", para)
        assert not re.search(r"\d", stripped), (rel, re.findall(r"\S*\d\S*", stripped))
    row = [ln for ln in (REPO / "docs/RED-TEAM.md").read_text().splitlines()
           if "posthoc_oracle_converse" in ln or "v22_oracle_converse" in ln]
    assert len(row) == 1 and "D119" in row[0]


def test_decision_entry_exists_and_is_dated_with_a_reversal_clause():
    text = (REPO / "docs/DECISIONS.md").read_text()
    m = re.search(r"^## D119 .*$", text, re.MULTILINE)
    assert m and "POST HOC" in m.group(0) and re.search(r"\(\d{4}-\d{2}-\d{2}\)$", m.group(0))
    body = text[m.end():]
    nxt = re.search(r"^## D\d{3}", body, re.MULTILINE)
    body = body[:nxt.start()] if nxt else body
    assert "Reversal" in body and "results/v22_oracle_converse/" in body
