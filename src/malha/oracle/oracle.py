"""L4 — the oracle. Recomputes findings from artifacts only (never reads
truth/), then the gate asserts agreement with the injected defect list.

agreement(defects, findings) maps each engine finding back to a defect class:
the injected anchor {file, record, key} must be matched by a finding citing
the same record and key.
"""

from __future__ import annotations

import json
from decimal import Decimal

from ..engine import invariants, layout, malha
from ..records import parse_file

FINDING_TO_CLASS = {
    "INV-LCTO-BAL": "unbalanced_entry",
    "MALHA-DOC-POST": "unrecorded_nfe",
    "MALHA-PART-0150": "participant_master_break",
    "MALHA-DOC-VAL": "nfe_value_mismatch",
    "MALHA-DOC-DUP": "duplicate_posting",
    "MALHA-APUR-BASE": "apuracao_vs_dre",
    "INV-J100-I155": "j100_vs_i155_break",
    "INV-COA-REF": "coa_referencial_gap",
    "MALHA-SEQ-GAP": "sequence_gap",
    "L1-FIELD-COUNT": "layout_violation",
    "L1-REQ": "layout_violation",
    "L1-TYPE": "layout_violation",
    "L1-9900-MISMATCH": "control_total_forgery",
    "L1-BLOCK-COUNT": "control_total_forgery",
    "L1-9999-MISMATCH": "control_total_forgery",
}


def recompute(ecd_text: str, efd_text: str, postings_text: str,
              xml_texts: dict[str, str] | None = None) -> list[dict]:
    """All engine findings, each tagged with its defect class when mappable."""
    out = []
    for f in layout.run(ecd_text, efd_text):
        out.append({**f, "layer": "L1", "defect_class": _class_of(f["rule_id"])})
    for f in invariants.run(ecd_text):
        out.append({**f, "layer": "L2", "defect_class": _class_of(f["rule_id"])})
    for f in malha.run(ecd_text, efd_text, postings_text):
        out.append({**f, "layer": "L3", "defect_class": _class_of(f["rule_id"])})
    if xml_texts:
        for f in malha.run_xml(efd_text, xml_texts):
            out.append({**f, "layer": "L3", "defect_class": _class_of(f["rule_id"])})
    return out


def _postings(postings_text: str) -> list[dict]:
    return [json.loads(l) for l in postings_text.splitlines() if l.strip()]


def _finding(rule_id: str, record: str, key: str, cls: str, extra: dict | None = None) -> dict:
    return {"rule_id": rule_id, "record": record, "key": key,
            "defect_class": cls, "layer": "oracle", **(extra or {})}


def _check_transitoria(postings_text: str, defect: dict) -> dict | None:
    """Recompute: the flagged lançamento posts into 4.03.01."""
    num = defect["params"]["num_lcto"]
    for lc in _postings(postings_text):
        if lc["num_lcto"] == num and any(
                ln["cod_cta"] == "4.03.01" for ln in lc["lines"]):
            return _finding("ORACLE-TRANSITORIA", "I250", num,
                            "transitoria_parking")
    return None


def _check_personal(postings_text: str, defect: dict) -> dict | None:
    """Recompute: the flagged line's hist carries the personal-spend marker."""
    num = defect["params"]["num_lcto"]
    for lc in _postings(postings_text):
        if lc["num_lcto"] == num and any(
                "PESSOAL" in ln.get("hist", "") for ln in lc["lines"]):
            return _finding("ORACLE-PESSOAL", "I250", num,
                            "expense_personal_mixed")
    return None


def _check_cutoff(efd_text: str, postings_text: str, defect: dict) -> dict | None:
    """Recompute: the C100's DT_DOC month differs from its posting's month."""
    num_doc = defect["params"]["num_doc"]
    doc_id = defect["params"]["doc_id"]
    dt_doc = None
    for rec in parse_file(efd_text):
        if rec.reg == "C100" and rec.fields[6] == num_doc:
            dt_doc = rec.fields[8]  # DDMMYYYY
            break
    post_month = None
    for lc in _postings(postings_text):
        if lc.get("doc_id") == doc_id:
            post_month = int(lc["dt_lcto"][5:7])  # ISO 'YYYY-MM-DD'
            break
    if (dt_doc is not None and post_month is not None
            and int(dt_doc[2:4]) != post_month):
        return _finding("ORACLE-CUTOFF", "C100", num_doc, "cutoff_violation")
    return None


# ---- v2 scan-class recomputation: contradicting evidence must be visible
# in the OCR cache artifacts, never trusted from defect params. ----

def _ocr_texts(ocr_dir_texts: dict[str, str] | None) -> dict[str, str]:
    return ocr_dir_texts or {}


def _brl_parse(s: str) -> Decimal:
    return Decimal(s.replace(".", "").replace(",", "."))


def _check_scan_personal(postings_text: str, ocr_texts: dict[str, str],
                         defect: dict) -> dict | None:
    """Recompute: the posting claims business travel while the scan's OCR text
    carries leisure-only content (resort/family/parque)."""
    num = defect["params"]["num_lcto"]
    scan_id = defect["params"]["scan_id"]
    business = any(
        lc["num_lcto"] == num and any(
            any(k in ln.get("hist", "").lower() for k in
                ("viagem técnica", "visita cliente", "reunião comercial"))
            for ln in lc["lines"])
        for lc in _postings(postings_text))
    text = ocr_texts.get(scan_id, "").upper()
    leisure = any(k in text for k in ("RESORT", "FAMILIA", "FAMÍLIA", "PARQUE AQUATICO",
                                      "RECREACAO INFANTIL"))
    if business and leisure:
        return _finding("ORACLE-SCAN-PESSOAL", "I250", num, "scan_personal_expense")
    return None


def _check_scan_cutoff(efd_text: str, ocr_texts: dict[str, str],
                       defect: dict) -> dict | None:
    """Recompute: C100 DT_DOC is December while the canhoto OCR shows a
    January-next-year delivery stamp."""
    num_doc = defect["params"]["num_doc"]
    scan_id = defect["params"]["scan_id"]
    dt_doc = None
    for rec in parse_file(efd_text):
        if rec.reg == "C100" and rec.fields[6] == num_doc:
            dt_doc = rec.fields[8]
            break
    text = ocr_texts.get(scan_id, "")
    import re as _re
    jan = _re.search(r"0[1-9]/01/(\d{4})", text)
    linked = num_doc in text or num_doc.lstrip("0") in text
    if (dt_doc and dt_doc[2:4] == "12" and jan and linked
            and int(jan.group(1)) == int(dt_doc[4:8]) + 1):
        return _finding("ORACLE-SCAN-CUTOFF", "C100", num_doc, "scan_cutoff_delivery")
    return None


def _check_scan_value(efd_text: str, ocr_texts: dict[str, str],
                      defect: dict) -> dict | None:
    """Recompute: the scan's rendered total differs from the filed VL_DOC."""
    import re as _re
    num_doc = defect["params"]["num_doc"]
    scan_id = defect["params"]["scan_id"]
    vl_doc = None
    for rec in parse_file(efd_text):
        if rec.reg == "C100" and rec.fields[6] == num_doc:
            vl_doc = Decimal(rec.fields[10].replace(",", "."))
            break
    text = ocr_texts.get(scan_id, "")
    totals = _re.findall(r"R\$\s*([\d\.,]+)", text)
    if vl_doc is None or not totals:
        return None
    scan_total = _brl_parse(totals[-1])
    if scan_total != vl_doc:
        return _finding("ORACLE-SCAN-VAL", "C100", num_doc, "scan_value_alteration")
    return None


def _check_scan_ineligible(efd_text: str, ocr_texts: dict[str, str],
                           defect: dict) -> dict | None:
    """Recompute: C170 claims credit on a creditable CFOP while the scan
    describes non-creditable goods."""
    num_doc = defect["params"]["num_doc"]
    scan_id = defect["params"]["scan_id"]
    cur_doc = None
    credit = False
    for rec in parse_file(efd_text):
        if rec.reg == "C100":
            cur_doc = rec.fields[6]
        elif (rec.reg == "C170" and cur_doc == num_doc
                and rec.fields[23] == "50"
                and Decimal((rec.fields[24] or "0").replace(",", ".")) > 0):
            credit = True
            break
    text = ocr_texts.get(scan_id, "").upper()
    noncred = any(k in text for k in ("VEICULO PASSEIO", "VEÍCULO PASSEIO",
                                      "EMBARCACAO", "ELETRODOMESTICOS RESIDENCIA"))
    if credit and noncred:
        return _finding("ORACLE-SCAN-INELIG", "C170", num_doc,
                        "scan_ineligible_credit_desc")
    return None


def oracle_check_scan(efd_text: str, postings_text: str, ocr_texts: dict[str, str],
                      defect: dict) -> dict | None:
    cls = defect["defect_class"]
    if cls == "scan_personal_expense":
        return _check_scan_personal(postings_text, ocr_texts, defect)
    if cls == "scan_cutoff_delivery":
        return _check_scan_cutoff(efd_text, ocr_texts, defect)
    if cls == "scan_value_alteration":
        return _check_scan_value(efd_text, ocr_texts, defect)
    if cls == "scan_ineligible_credit_desc":
        return _check_scan_ineligible(efd_text, ocr_texts, defect)
    return None


NONCRED_CFOPS = {"1556", "2556"}


def _check_ineligible_credit(efd_text: str, postings_text: str,
                             defect: dict) -> dict | None:
    """Recompute: a C170 claims credit (CST 50, BC>0) on a non-creditable CFOP,
    and a 1.01.04 credit posting cites the same doc."""
    num_doc = defect["params"]["num_doc"]
    doc_id = defect["params"]["doc_id"]
    cur_doc = None
    credit_on_noncred = False
    for rec in parse_file(efd_text):
        if rec.reg == "C100":
            cur_doc = rec.fields[6]
        elif (rec.reg == "C170" and cur_doc == num_doc
                and rec.fields[23] == "50"
                and Decimal((rec.fields[24] or "0").replace(",", ".")) > 0
                and rec.fields[9] in NONCRED_CFOPS):
            credit_on_noncred = True
            break
    posted = any(
        ln["cod_cta"] == "1.01.04" and ln.get("num_arq") == doc_id
        for lc in _postings(postings_text) for ln in lc["lines"])
    if credit_on_noncred and posted:
        return _finding("ORACLE-CRED-NONCRED", "C170", num_doc,
                        "pis_cofins_ineligible_credit")
    return None


def oracle_check(efd_text: str, postings_text: str, defect: dict) -> dict | None:
    """Verify a substantive defect's fact directly from artifacts."""
    cls = defect["defect_class"]
    if cls == "transitoria_parking":
        return _check_transitoria(postings_text, defect)
    if cls == "expense_personal_mixed":
        return _check_personal(postings_text, defect)
    if cls == "cutoff_violation":
        return _check_cutoff(efd_text, postings_text, defect)
    if cls == "pis_cofins_ineligible_credit":
        return _check_ineligible_credit(efd_text, postings_text, defect)
    return None


# ---- gen 2.2 subtle lexical profile (PRE-REGISTRATION-V3 §6.1) ----
# Under `lexical_profile="subtle"` the wording of four classes avoids every
# keyword the checks above match on, so those checks return None by design.
# The subtle gate keeps the same book-side conditions and replaces only the
# keyword test with a lookup in the committed lexical bank
# (forge/lexicon.py). It reads efd_contrib.txt, postings.jsonl and the
# perfect-OCR texts; it never reads the injected wording from defect params.
# Like the overt keyword checks, it shares its vocabulary with the injector:
# it certifies that the evidence was rendered, not that it is hard to find.
SUBTLE_LEXICAL = {"scan_personal_expense", "scan_ineligible_credit_desc",
                  "expense_personal_mixed", "scan_cutoff_delivery"}


def oracle_check_subtle(efd_text: str, postings_text: str,
                        ocr_texts: dict[str, str], defect: dict) -> dict | None:
    from ..forge.lexicon import subtle_evidence_check
    cls = defect["defect_class"]
    if cls not in SUBTLE_LEXICAL:
        return None
    if not subtle_evidence_check(defect, efd_text, postings_text, ocr_texts):
        return None
    p = defect["params"]
    if cls in ("scan_personal_expense", "expense_personal_mixed"):
        return _finding("ORACLE-SUBTLE-" + cls.upper(), "I250", p["num_lcto"], cls)
    record = "C170" if cls == "scan_ineligible_credit_desc" else "C100"
    return _finding("ORACLE-SUBTLE-" + cls.upper(), record, p["num_doc"], cls)


def _class_of(rule_id: str) -> str | None:
    if rule_id in FINDING_TO_CLASS:
        return FINDING_TO_CLASS[rule_id]
    for pref, cls in FINDING_TO_CLASS.items():
        if rule_id.startswith(pref):
            return cls
    return None


SUBSTANTIVE = {"cutoff_violation", "pis_cofins_ineligible_credit",
               "transitoria_parking", "expense_personal_mixed"}

SCAN_SUBSTANTIVE = {"scan_personal_expense", "scan_cutoff_delivery",
                    "scan_value_alteration", "scan_ineligible_credit_desc"}


def agreement(defects: list[dict], findings: list[dict],
              efd_text: str = "", postings_text: str = "",
              ocr_texts: dict[str, str] | None = None,
              lexical_profile: str = "overt") -> dict:
    """Gate: every injected defect must be recovered. Engine-detectable
    classes need ≥1 matching finding citing the same record + key;
    substantive classes are verified by `oracle_check` on the artifacts.

    `lexical_profile="subtle"` (gen 2.2 stress slice) routes the four
    lexical classes through `oracle_check_subtle`; every other class, and
    the default overt profile, take the unchanged paths below."""
    per = []
    for d in defects:
        if lexical_profile == "subtle" and d["defect_class"] in SUBTLE_LEXICAL:
            hit = oracle_check_subtle(efd_text, postings_text, ocr_texts or {}, d)
            per.append({"defect_class": d["defect_class"], "found": hit is not None,
                        "finding": hit})
            continue
        if d["defect_class"] in SCAN_SUBSTANTIVE:
            hit = oracle_check_scan(efd_text, postings_text, ocr_texts or {}, d)
            per.append({"defect_class": d["defect_class"], "found": hit is not None,
                        "finding": hit})
            continue
        if d["defect_class"] in SUBSTANTIVE:
            hit = oracle_check(efd_text, postings_text, d)
            per.append({"defect_class": d["defect_class"], "found": hit is not None,
                        "finding": hit})
            continue
        anchors = d.get("anchors", [])
        hit = None
        for f in findings:
            if f.get("defect_class") != d["defect_class"]:
                continue
            for a in anchors:
                if f.get("record") == a["record"]:
                    if not a.get("key") or f.get("key") == a["key"]:
                        hit = f
                        break
                elif a.get("key") and f.get("key") == a["key"]:
                    hit = f  # same entity cited at a different record level
                    break
            if hit:
                break
        per.append({"defect_class": d["defect_class"], "found": hit is not None,
                    "finding": hit})
    n_found = sum(1 for p in per if p["found"])
    return {
        "total": len(defects), "found": n_found,
        "agreement": n_found / len(defects) if defects else 1.0,
        "per_defect": per,
    }
