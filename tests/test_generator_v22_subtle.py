"""gen 2.2 `lexical_profile="subtle"`: non-keyword evidence, benign texture,
same 19-class schema and pricing inputs."""
import json

import pytest

from malha.forge import lexicon
from malha.forge.defects import REGISTRY
from malha.forge.generator import (
    N_SCANS,
    SCAN_INVENTORY,
    build_world,
    emit,
    scan_inventory,
    world_hash,
)
from malha.oracle.oracle import agreement, oracle_check, oracle_check_scan, recompute

LEX = ["scan_personal_expense", "scan_ineligible_credit_desc",
       "expense_personal_mixed", "scan_cutoff_delivery"]


def _emit(tmp_path, seed, classes, profile="subtle"):
    w = build_world(seed, defect_classes=classes, lexical_profile=profile)
    emit(w, tmp_path)
    efd = (tmp_path / "efd_contrib.txt").read_text()
    post = (tmp_path / "postings.jsonl").read_text()
    ocr = {p.stem: json.loads(p.read_text())["full_text"]
           for p in (tmp_path / "truth" / "ocr_perfect").glob("*.json")}
    defects = json.loads((tmp_path / "defects.json").read_text())
    return w, efd, post, ocr, defects


def _all_bank_strings():
    out = []
    for sc in lexicon.SUBTLE_LEISURE_RECEIPTS:
        out += sc["lines"] + [sc["guest"]]
    out += lexicon.SUBTLE_NONCRED_DESCR + lexicon.SUBTLE_PERSONAL_HIST
    for bank in lexicon.BENIGN_RECEIPTS.values():
        for sc in bank:
            out += sc["lines"] + [sc["guest"]]
    for v in lexicon.BENIGN_PRODUCT_PARAPHRASE.values():
        out += v
    out += lexicon.BENIGN_HIST_SUFFIX
    return out


def test_bank_has_no_legacy_keyword():
    for s in _all_bank_strings():
        assert not lexicon.has_legacy_keyword(s), s
    assert not lexicon.LEGACY_JAN_STAMP.search(lexicon.stamp_subtle(5, 1, 2026))


def test_bank_fits_the_renderers():
    for sc in lexicon.SUBTLE_LEISURE_RECEIPTS + [s for b in lexicon.BENIGN_RECEIPTS.values() for s in b]:
        assert 2 <= len(sc["lines"]) <= 3
        assert all(len(ln) <= lexicon.RECEIPT_LINE_MAX for ln in sc["lines"]), sc
        assert len(sc["guest"]) <= 36
    for s in lexicon.SUBTLE_NONCRED_DESCR + [x for v in lexicon.BENIGN_PRODUCT_PARAPHRASE.values() for x in v]:
        assert len(s) <= lexicon.DANFE_DESCR_MAX, s


def test_benign_and_defect_banks_are_disjoint():
    from malha.forge.economy import PRODUCT_WORDS
    assert set(lexicon.BENIGN_PRODUCT_PARAPHRASE) == set(PRODUCT_WORDS)
    for bank in lexicon.BENIGN_RECEIPTS.values():
        for sc in bank:
            assert lexicon.leisure_receipt_hit(" ".join(sc["lines"] + [sc["guest"]])) is None
    for v in lexicon.BENIGN_PRODUCT_PARAPHRASE.values():
        for s in v:
            assert lexicon.noncred_descr_hit(s) is None
    for s in lexicon.BENIGN_HIST_SUFFIX:
        assert lexicon.personal_hist_hit("Conta energia" + s) is None


def test_schema_is_still_19_classes():
    from pathlib import Path
    tax = json.loads((Path(__file__).resolve().parents[1] / "taxonomy.json").read_text())
    assert {c["id"] for c in tax["defect_classes"]} == set(REGISTRY)
    assert len(REGISTRY) == 19


@pytest.mark.parametrize("seed", [101, 102, 103])
def test_subtle_inventory_is_fixed_and_shared_with_overt(seed):
    ref = build_world(seed, defect_classes=[])
    for classes in ([], LEX, ["scan_value_alteration"] + LEX[:2]):
        w = build_world(seed, defect_classes=classes, lexical_profile="subtle")
        assert scan_inventory(w["scan_plans"]) == SCAN_INVENTORY
        assert [p["scan_id"] for p in w["scan_plans"]] == [p["scan_id"] for p in ref["scan_plans"]]


@pytest.mark.parametrize("seed", [101, 104])
def test_subtle_defects_evade_keywords_and_are_recomputable(seed, tmp_path):
    _w, efd, post, ocr, defects = _emit(tmp_path, seed, LEX + ["scan_value_alteration"])
    assert len(list((tmp_path / "docs" / "scans").glob("*.png"))) == N_SCANS
    assert [d["defect_class"] for d in defects].count("scan_value_alteration") == 1
    # no legacy keyword anywhere an agent or a floor can read
    for sid, text in ocr.items():
        assert not lexicon.has_legacy_keyword(text), text
        if sid.endswith("-CANH"):     # the frozen floors' DD/01/<next year> stamp regex
            assert "2026" not in lexicon.LEGACY_JAN_STAMP.findall(text), text
    hists = [ln["hist"] for l in map(json.loads, post.splitlines()) for ln in l["lines"]]
    assert not any("PESSOAL" in h or "FAMILIA" in h for h in hists)
    for d in defects:
        cls = d["defect_class"]
        if cls in LEX:
            # the frozen keyword oracle cannot see it ...
            legacy = (oracle_check(efd, post, d) if cls == "expense_personal_mixed"
                      else oracle_check_scan(efd, post, ocr, d))
            assert legacy is None, cls
            # ... the bank-lookup reference recomputation can
            assert lexicon.subtle_evidence_check(d, efd, post, ocr), cls
    # non-lexical classes stay under the frozen oracle, unchanged
    findings = recompute((tmp_path / "ecd.txt").read_text(), efd, post)
    rest = [d for d in defects if d["defect_class"] not in LEX]
    assert agreement(rest, findings, efd, post, ocr)["agreement"] == 1.0


def test_subtle_reference_check_is_silent_on_decoys(tmp_path):
    """A defect-free subtle world is full of benign texture; pointing the
    reference check at every scan / narration must find nothing."""
    w, _efd, post, ocr, defects = _emit(tmp_path, 102, [])
    assert defects == []
    assert w["scan_textures"]
    for text in ocr.values():
        assert lexicon.leisure_receipt_hit(text) is None
        assert lexicon.noncred_descr_hit(text) is None
        assert not any(m.group(2) == "JAN" for m in lexicon.SUBTLE_STAMP.finditer(lexicon.norm(text)))
    lctos = [json.loads(ln) for ln in post.splitlines()]
    hists = [ln["hist"] for l in lctos for ln in l["lines"]]
    assert not any(lexicon.personal_hist_hit(h) for h in hists)
    assert sum(" — " in h for h in hists) >= lexicon.N_HIST_DECOYS


def test_subtle_texture_removes_structural_cues(tmp_path):
    """Receipt line count / guest line, 'scan descr != booked descr' and
    'stamp format' must not separate defect scans from baseline scans."""
    w = build_world(103, defect_classes=LEX, lexical_profile="subtle")
    by_id = {d.doc_id: d for d in w["docs"]}
    tex, ov = w["scan_textures"], w["scan_overrides"]
    for p in w["scan_plans"]:
        sid = p["scan_id"]
        merged = {**tex.get(sid, {}), **ov.get(sid, {})}
        doc = by_id[p["doc_id"]]
        if p["scan_type"] == "receipt":
            assert 2 <= len(merged["lines"]) <= 3 and merged["guest"]
            assert sum(i["vl_item"] for i in merged["items"]) == doc.vl_doc
        elif p["scan_type"] == "canhoto":
            assert lexicon.SUBTLE_STAMP.search(merged["delivery_stamp"])
        elif p["scan_type"] == "danfe" and doc.direction == "in":
            assert merged["items"][0]["descr"] != doc.items[0].descr


def test_subtle_pricing_inputs_match_overt():
    """Same seed, same classes: the wording changes, the priced quantities
    (class, vl_doc, credits) and anchors' record types do not."""
    classes = ["scan_personal_expense", "scan_ineligible_credit_desc", "scan_cutoff_delivery"]
    o = build_world(105, defect_classes=classes, lexical_profile="overt")
    s = build_world(105, defect_classes=classes, lexical_profile="subtle")
    assert o["company"]["receita_bruta_periodo"] == s["company"]["receita_bruta_periodo"]
    assert o["signature"] == s["signature"]
    for a, b in zip(o["defects"], s["defects"]):
        assert a["defect_class"] == b["defect_class"]
        assert [x["record"] for x in a["anchors"]] == [x["record"] for x in b["anchors"]]
        assert set(a["params"]) == set(b["params"])


def test_subtle_determinism(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        emit(build_world(104, defect_classes=LEX, lexical_profile="subtle"), d,
             scan_noise="mild_scan")
    assert world_hash(a) == world_hash(b)


def test_overt_world_is_unaffected_by_subtle_profile_code():
    w = build_world(101, defect_classes=["expense_personal_mixed"])
    assert "scan_textures" not in w
    lc = next(l for l in w["lctos"] if l["num_lcto"] == w["defects"][0]["params"]["num_lcto"])
    assert any("PESSOAL" in ln["hist"] for ln in lc["lines"])


def test_unknown_profile_rejected():
    with pytest.raises(ValueError):
        build_world(101, defect_classes=[], lexical_profile="vague")
